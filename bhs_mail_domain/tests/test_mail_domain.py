from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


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
