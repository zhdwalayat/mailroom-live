# Email rules

An issue is a text file with a `Subject:` line, a `Preview:` line and then the
body. Each broken rule below counts as one problem.

| Rule | A problem is |
|---|---|
| Subject | No `Subject:` line, an empty subject, or more than 50 characters |
| Preview | No `Preview:` line, an empty preview, or more than 90 characters |
| Repeated subject | The preview contains the whole subject, in any capitals |
| First name | The body does not contain `{{first_name}}` |
| Link | The body does not have exactly one link starting `http://` or `https://` |
| Secure link | A link starts `http://` instead of `https://`; each such link is a problem of its own |
| Greeting | No line in the body starts with `Hi ` |
| Footer | The body lacks `{{company_address}}` or `{{unsubscribe_url}}` |
| Placeholder | A `{{...}}` in the subject, preview or body that a send cannot fill; each different one is a problem of its own. The known ones are `{{first_name}}`, `{{company_address}}`, `{{unsubscribe_url}}`, `{{offer}}` and `{{delivery_areas}}` |

Spaces before and after the subject and the preview are not counted.

`mailroom check` shows the line of a problem that sits on one, for example
`Line 2: Preview is too long: 91 characters, limit 90`. Something missing has no
line number.

Subject and preview length count what Python's `len()` counts: Unicode code
points, not the characters you see. `👍🏽` shows as one character and counts as 2.
