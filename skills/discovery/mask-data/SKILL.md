---
name: mask-data
description: Masks secrets and personal data in a capture and reports what was masked. Use after name-essentials, and again whenever an unmasking question is settled.
metadata:
  status: stub
---

# mask-data

Stub.

Masks secrets and personal data by default, and reports every field it masked. Masking is a conversation. A later step that needs a masked field raises an unmasking question. The person settles it, the answer is logged, and mask-data runs again.

## Inputs

- The capture
- The essentials list
- Settled unmasking answers, if any

## What to mask

Mask by span, not by whole value, so the rest of the value stays readable. Mask where the data is first parsed, before anything is stored.

**Secrets** are always masked:
- credential shapes: cloud access keys, code-host and chat tokens, JWTs, private key blocks, bearer tokens, signatures on signed URLs, webhook secrets, the build server's encrypted secrets;
- key=value pairs whose key names a secret, such as password, secret, token or api_key;
- secrets on command lines (password flags) and in SQL (passwords set in user statements);
- tokens that look machine-generated: mixed case with many case switches. Leave hex values (hashes, UUIDs), paths, URLs and base64 digests alone;
- cookies and session values;
- build parameters: deny by default, and allow names one at a time after review.

**Personal data** is replaced by a profile (length and counts of each character class), so its shape stays useful. Find it by field name or by shape:
- names, birthdates, care or appointment dates, addresses;
- emails (keep the domain), phone numbers;
- government, insurance and record IDs;
- balances, clinical and demographic values;
- public IP addresses (keep the first octet).

**Identifier columns** get credential shapes only, so joins still work: logins, branches, versions, labels. **New columns** get every rule until someone decides otherwise. Masking must be **idempotent**: masking masked data changes nothing.

## The masking report

For every masked field, record:
- the source, entity and field;
- the rule that masked it;
- how many values it masked;
- why it was masked;
- what later steps need the field for;
- how to get the value back if an unmasking question is settled.

Also record exposure counts by kind, and rule counts as a review queue. Count noise-scrub rules too.

## The unmasking question

When a step needs a masked field, it does not unmask the field itself. It raises a question that names the field, the need, and the least unmasking that would meet it. In order:

1. a consistent hash;
2. keep the structure, drop the value (for example, an email's domain);
3. a narrower rule;
4. unmasked locally only;
5. fully unmasked.

The person settles the question and the answer goes in the decision log. Then mask-data runs again, and replace-copies after it.

## Outputs

- The masked capture
- The masking report
- Decision log

## May ask a person

Only unmasking questions, and only about personal data.

## Principles

- Secrets stay masked, always.
- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Mask by default, report everything masked, and unmask only as far as a settled question allows.
