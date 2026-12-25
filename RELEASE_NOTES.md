# Email Sender Control - Odoo 20

Module: `bhs_mail_domain`
Version: `20.0.1.0.2`

## Changes

Use Odoo 20 config APIs; parse sender and compare exact allowed domain to block lookalikes.

20.0.1.0.2: without Set Email From, outside senders and their Reply-To stay unchanged. With both settings filled, a user who may write outgoing mails (Administration / Settings) can send by hand a mail written by someone else: it is delivered once and marked as sent. Before, an outside sender raised an AccessError, and a sender of an allowed domain was delivered but marked as failed, so a retry sent it twice. The send runs with the rights of the mail queue after the access check. Without both settings, Odoo decides alone: it refuses such a mail before delivery when the user cannot edit its message.

## Verification

20.0.1.0.2: eleven tests passed on CE/EE.

Previous release: Three focused tests, including notexample.com case, and settings API/rights passed on CE/EE. Complete Free suite: 203 tests per CE/EE edition; zero test failures or errors.

## Limits

SMTP mocked; real v19 upgrade unverified.
