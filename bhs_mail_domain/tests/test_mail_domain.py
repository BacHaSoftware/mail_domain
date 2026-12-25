from unittest.mock import patch

from odoo.addons.mail.tests.common import MockEmail
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestMailDomain(TransactionCase):
    def test_config_values_round_trip(self):
        settings = self.env['res.config.settings'].create({
            'sever_email_replace': 'noreply@example.com',
            'email_domains': 'example.com, trusted.org',
        })
        settings.set_values()

        self.assertEqual(
            self.env['ir.config_parameter'].sudo().get_str('sever_email_replace'),
            'noreply@example.com',
        )
        self.assertEqual(
            self.env['ir.config_parameter'].sudo().get_str('email_domains'),
            'example.com, trusted.org',
        )
        values = self.env['res.config.settings'].get_values()
        self.assertEqual(values['sever_email_replace'], 'noreply@example.com')
        self.assertEqual(values['email_domains'], 'example.com, trusted.org')

    def test_sender_replaced_only_outside_configured_domains(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_str('sever_email_replace', 'noreply@example.com')
        params.set_str('email_domains', 'example.com, trusted.org')
        mails = self.env['mail.mail'].create([
            {
                'email_from': 'employee@example.com',
                'email_to': 'recipient@example.net',
                'subject': 'Allowed sender',
                'body_html': '<p>Test</p>',
            },
            {
                'email_from': 'employee@external.net',
                'email_to': 'recipient@example.net',
                'subject': 'Replaced sender',
                'body_html': '<p>Test</p>',
            },
        ])
        allowed_reply_to = mails[0].reply_to

        with patch.object(type(mails), '_split_by_mail_configuration', return_value=[]):
            mails.send()

        self.assertEqual(mails[0].email_from, 'employee@example.com')
        self.assertEqual(mails[0].reply_to, allowed_reply_to)
        self.assertEqual(mails[1].email_from, 'noreply@example.com')
        self.assertEqual(mails[1].reply_to, 'employee@external.net')

    def test_lookalike_domain_does_not_bypass_sender_replacement(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_str('sever_email_replace', 'noreply@example.com')
        params.set_str('email_domains', 'example.com, trusted.org')
        mail = self.env['mail.mail'].create({
            'email_from': 'Someone <employee@notexample.com>',
            'email_to': 'recipient@example.net',
            'subject': 'Lookalike domain',
            'body_html': '<p>Test</p>',
        })
        with patch.object(type(mail), '_split_by_mail_configuration', return_value=[]):
            mail.send()
        self.assertEqual(mail.email_from, 'noreply@example.com')
        self.assertEqual(mail.reply_to, 'Someone <employee@notexample.com>')

    def test_sender_kept_without_replacement_address(self):
        params = self.env['ir.config_parameter'].sudo()
        params.set_str('sever_email_replace', None)
        params.set_str('email_domains', 'example.com')
        mails = self.env['mail.mail'].create([{
            'email_from': 'employee@external.net',
            'email_to': 'recipient@example.net',
            'reply_to': reply_to,
            'subject': 'No replacement',
            'body_html': '<p>Test</p>',
        } for reply_to in (False, 'answers@external.net')])
        with patch.object(type(mails), '_split_by_mail_configuration', return_value=[]):
            mails.send()
        self.assertEqual(mails.mapped('email_from'), ['employee@external.net'] * 2)
        self.assertEqual(mails.mapped('reply_to'), [False, 'answers@external.net'])


@tagged('post_install', '-at_install')
class TestManualSend(HttpCase, MockEmail):
    """Mail written by someone else, sent by hand. The buttons are called over HTTP: like for a real click, nothing is in
    cache, which matters because values in cache hide the access checks of the message."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = new_test_user(cls.env, login='mail_domain_admin', groups='base.group_user,base.group_system')
        cls.author = new_test_user(cls.env, login='mail_domain_author', groups='base.group_user',
                                   email='author@external.net')
        cls.document = cls.env['res.partner'].create({'name': 'Mail Domain Document'})
        cls._settings('noreply@example.com', 'example.com')

    @classmethod
    def _settings(cls, replacement, domains):
        params = cls.env['ir.config_parameter'].sudo()
        params.set_str('sever_email_replace', replacement)
        params.set_str('email_domains', domains)

    def _mail(self, email_from='author@external.net', with_document=False, **vals):
        if with_document:
            vals.update(model='res.partner', res_id=self.document.id)
        return self.env['mail.mail'].create({
            'author_id': self.author.partner_id.id,
            'email_from': email_from,
            'email_to': 'recipient@example.net',
            'reply_to': False,
            'subject': 'Written by someone else',
            'body_html': '<p>Test</p>',
            'auto_delete': False,
            **vals,
        })

    def _click(self, user, mail, button):
        """Returns the name of the error shown to the user, if any."""
        self.authenticate(user.login, user.login)
        self.env.flush_all()
        self.env.invalidate_all()
        response = self.url_open(f'/web/dataset/call_button/mail.mail/{button}', json={
            'jsonrpc': '2.0', 'method': 'call',
            'params': {'model': 'mail.mail', 'method': button, 'args': [mail.ids], 'kwargs': {}},
        }).json()
        self.env.invalidate_all()
        return response.get('error', {}).get('data', {}).get('name')

    def test_admin_sends_once(self):
        for button in ('send', 'action_send_and_close'):
            for email_from, sender, reply_to in (
                ('author@external.net', 'noreply@example.com', 'author@external.net'),
                ('author@example.com', 'author@example.com', False),
            ):
                for with_document in (False, True):
                    with self.subTest(button=button, email_from=email_from, document=with_document), \
                            self.mock_mail_gateway(), self.assertNoLogs('odoo.addons.mail.models.mail_mail', 'ERROR'):
                        mail = self._mail(email_from, with_document)
                        self.assertFalse(self._click(self.admin, mail, button))
                        self.assertEqual(len(self._mails), 1)
                        self.assertEqual(self._mails[0]['email_from'], sender)
                        self.assertEqual(mail.state, 'sent')
                        self.assertEqual(mail.email_from, sender)
                        self.assertEqual(mail.reply_to, reply_to)
                        # Retry, a second click and the queue deliver nothing more
                        self.assertFalse(self._click(self.admin, mail, 'action_retry'))
                        self.assertFalse(self._click(self.admin, mail, button))
                        self.env['mail.mail'].process_email_queue(email_ids=mail.ids)
                        self.assertEqual(len(self._mails), 1)
                        self.assertEqual(mail.state, 'sent')

    def test_admin_sends_auto_deleted_mail_once(self):
        with self.mock_mail_gateway(mail_unlink_sent=True), self.assertNoLogs('odoo.addons.mail.models.mail_mail', 'ERROR'):
            mail = self._mail(auto_delete=True)
            self.assertFalse(self._click(self.admin, mail, 'send'))
            self.assertEqual(len(self._mails), 1)
            self.assertFalse(mail.exists())

    def test_without_settings_core_decides(self):
        """Odoo alone refuses, before the delivery, a mail whose message the user cannot write."""
        for replacement, domains in ((None, None), (None, 'example.com'), ('noreply@example.com', None)):
            self._settings(replacement, domains)
            for email_from in ('author@external.net', 'author@example.com'):
                with self.subTest(replacement=replacement, domains=domains, email_from=email_from), \
                        self.mock_mail_gateway(), self.assertNoLogs('odoo.addons.mail.models.mail_mail', 'ERROR'):
                    mail = self._mail(email_from)
                    self.assertEqual(self._click(self.admin, mail, 'send'), 'odoo.exceptions.AccessError')
                    self.assertFalse(self._mails)
                    self.assertEqual(mail.state, 'outgoing')
                    self.assertEqual(mail.email_from, email_from)
                    mail = self._mail(email_from, with_document=True)
                    self.assertFalse(self._click(self.admin, mail, 'send'))
                    self.assertEqual(len(self._mails), 1)
                    self.assertEqual(self._mails[0]['email_from'], email_from)
                    self.assertEqual(mail.state, 'sent')

    def test_queue_sends_once(self):
        cron = self.env.ref('mail.ir_cron_mail_scheduler_action')
        for settings in (('noreply@example.com', 'example.com'), (None, None)):
            self._settings(*settings)
            self.env['mail.mail'].search([('state', '=', 'outgoing')]).cancel()
            mails = self._mail() | self._mail('author@example.com') | self._mail(with_document=True)
            self.env.flush_all()
            self.env.invalidate_all()
            with self.subTest(settings=settings), self.mock_mail_gateway(), \
                    self.assertNoLogs('odoo.addons.mail.models.mail_mail', 'ERROR'):
                for _run in range(2):
                    self.env['mail.mail'].with_user(cron.user_id).process_email_queue()
                self.assertEqual(len(self._mails), 3)
                self.assertEqual(set(mails.mapped('state')), {'sent'})
                outside = settings[0] or 'author@external.net'
                self.assertEqual(mails.mapped('email_from'), [outside, 'author@example.com', outside])

    def test_user_without_mail_access_is_refused(self):
        other = new_test_user(self.env, login='mail_domain_other', groups='base.group_user')
        portal = new_test_user(self.env, login='mail_domain_portal', groups='base.group_portal')
        for user in (self.author, other, portal):
            for email_from in ('author@external.net', 'author@example.com'):
                with self.subTest(user=user.login, email_from=email_from), self.mock_mail_gateway():
                    mail = self._mail(email_from)
                    self.assertEqual(self._click(user, mail, 'send'), 'odoo.exceptions.AccessError')
                    # values in cache: the access check itself must refuse, not a read of missing values
                    mail.read(['email_from', 'reply_to', 'state'])
                    with self.assertRaises(AccessError):
                        mail.with_user(user).send()
                    self.assertFalse(self._mails)
                    self.assertEqual(mail.state, 'outgoing')
                    self.assertEqual(mail.email_from, email_from)
                    self.assertFalse(mail.reply_to)
