# Email Sender Control - Odoo 20

Module: `bhs_mail_domain`
Version: `20.0.1.0.1`

## Changes

Use Odoo 20 config APIs; parse sender and compare exact allowed domain to block lookalikes.

## Verification

Three focused tests, including notexample.com case, and settings API/rights passed on CE/EE. Complete Free suite: 203 tests per CE/EE edition; zero test failures or errors.

## Limits

SMTP mocked; real v19 upgrade unverified.
