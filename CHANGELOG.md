# Changelog

## 0.2.0

**Verdicts**
- A confirmed helpline, link or job listing no longer lowers the weight of other warning signs in the same message.
- *No major warning signs* now needs every number, link, email and payment ID to be confirmed, and never appears next to a request for an OTP, fee, app install or ID details.
- Google Forms, Google Sites, shared files and redirect links no longer count as an organisation's official site.
- A number counts as official only if the official page's search result shows it.
- "Don't tell anyone" and "do not delay" no longer hide an OTP request.
- New warning signs: app installs (APK), requests for ID or bank details, secrecy, forms in an organisation's name. New schemes: traffic challan and FASTag, gas connection.
- Requests the AI reader finds in other languages now count.
- The basic rules, used when the AI reader is unavailable, catch more: cut-off threats with a mobile number, job fees in Hindi, impossible returns.
- Fewer false alarms: everyday uses of "court", "police station", "video call" and "WhatsApp"; domains such as apply.com.
- Official domains: 94 organisations (was 54), with the banks' real `.bank.in` addresses. Sites on shared hosts (`x.vercel.app`) are looked up individually.

**Privacy**
- Also removes "482913 is your OTP", PINs, CVVs, passwords and account numbers before text reaches the AI.
- `SCAMURAI_STORE_REPORTS=false` now writes no AI readings either. Search queries are no longer stored.
- "Hide details" blacks out parts of a screenshot in the browser, before it is sent.
- Real people's numbers and emails removed from the demo recordings.
- Delete a report, a privacy page, and `SCAMURAI_LLM_PRIVATE` for providers that keep nothing.

**Server**
- Per-person access tokens with daily limits. **Changed:** `/?token=…` no longer works; sign in on the page.
- Uploads are cut off at the limit even without a declared size. Rate limits work behind a proxy.
- Cancelling a check stops its searches; one check's timeout no longer ends another's.
- Configurable AI limit, bounded queue, `/healthz`, `/metrics`, logs on by default, hourly clean-up, `scamurai backup`.
- A restart lets running checks finish, and the page retries once by itself.
- Retired AI models replaced; brief provider outages are retried. `scamurai doctor` checks the OpenRouter key.
- Pillow 13 and other updated packages.

**Page**
- Hindi interface, sign-in, votes on verdicts, and a clear message when a check is cut off.
- Hinglish reports say "asli" again where a rename had put "Scamurai".

## 0.1.0

First version, for the SerpApi India Hackathon 2026.
