from email.utils import parseaddr

from odoo import models, fields, api

class ResConfigSettings(models.TransientModel):

    _inherit = 'res.config.settings'

    sever_email_replace = fields.Char(string="Set Email From", help='Set default one email from to send mail from server', readonly=False)
    email_domains = fields.Char(string="Domain Email", help='If email domain is set, emails have domain similar to email domain are keep stable', readonly=False)

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        params = self.env['ir.config_parameter'].sudo()
        sever_email_replace = params.get_str('sever_email_replace') or False
        email_domains = params.get_str('email_domains') or False
        res.update({
            'sever_email_replace': sever_email_replace,
            'email_domains': email_domains,
        })

        return res

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_str("sever_email_replace", self.sever_email_replace or None)
        params.set_str("email_domains", self.email_domains or None)

class MailMail(models.Model):
    _inherit = 'mail.mail'

    def send(self, auto_commit=False, raise_exception=False, post_send_callback=None):
        params = self.env['ir.config_parameter'].sudo()
        sever_email_replace = params.get_str('sever_email_replace')
        email_domains = params.get_str('email_domains')
        if not (sever_email_replace and email_domains):
            # nothing to replace: core alone, before any read of the mails. A value of the message left in cache would
            # hide the access check core relies on, and core would deliver a mail it then fails to mark as sent.
            return super().send(auto_commit, raise_exception, post_send_callback)
        # The sender, and the message_id core writes after the delivery, belong to the mail.message, writable only by its
        # author or through its document. Whoever may write the outgoing mail sends it like the mail queue does: sudo for
        # the whole send, else core delivers the mail, fails on message_id and a retry delivers it again.
        self.check_access('write')
        mails = self.sudo()
        email_domain_lst = {domain.strip().lower() for domain in email_domains.replace(',', ' ').split()
                            if domain.strip()}
        for rec in mails:
            if rec.email_from:
                sender = parseaddr(rec.email_from)[1]
                sender_domain = sender.rsplit('@', 1)[-1].lower() if '@' in sender else ''
                domain_is_in_email = sender_domain in email_domain_lst
                if not domain_is_in_email:
                    if not rec.reply_to:
                        rec.reply_to = rec.email_from
                    rec.email_from = sever_email_replace
        return super(MailMail, mails).send(auto_commit, raise_exception, post_send_callback)
