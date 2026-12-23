# Changelog

## 0.4.0

**Verdicts** (final audit)
- *No major warning signs* is now given only to a bare number or link lookup, or a text made up entirely of recognised notice sentences. Its headline names the number or link that was confirmed and says this doesn't vouch for the message.
- New warning signs: a family emergency that needs money, "sent by mistake, send it back", a prize to claim by phone. Pay-per-like tasks, promised multiples and deposits before a visit are recognised.
- Links written as "(dot)", ", com" or ". com" and bare public IP addresses are read.
- A finished payment is no longer reported as a payment request. A delivery agent's number or your own number isn't judged as a helpline by itself.
- "Backed by sources" is only said when there are sources.

**Privacy**
- Card, account, PIN, CVV and OTP removal handles more separators and orders. The link and phone fields are cleaned too.

**Demo and hosting**
- `SCAMURAI_PUBLIC_DEMO`: an open demo without sign-in, on recorded examples only. It saves nothing and tells visitors that their own messages only get a basic check.
- The platform's `PORT` is used. `SCAMURAI_CLIENT_IP_HEADER` gives each visitor their own limit behind platforms such as Vercel.
- A shared access token can no longer delete everybody's reports at once.

**Page**
- Hindi reports are fully in Hindi, including how the verdict was reached.
- Better text contrast. Keyboard: the examples stay in view, "Hide details" works without a mouse, and focus moves to the verdict.

**Evaluation**
- `eval/blind.json`: 60 messages written without seeing the rules.

## 0.3.0

**Interface**
- Complete redesign in ink and paper: a warm paper background, black ink, one vermilion accent, serif headlines, hard print-style shadows. No gradients or glow.
- The first screen shows a sample scam message being examined: its suspicious parts are underlined one by one, each finding appears beside it, and a verdict stamp lands. It tilts in 3D with the pointer.
- A flat sun (plain WebGL, no library) sits behind the page and follows the check: vermilion at rest, indigo while searching, deep red for *High risk*, green for *No major warning signs*.
- The last section shows a scam message being cut in two by a brush stroke (scam + samurai). Swipe across it to cut at your own angle; each cut brings a different scam.
- While a check runs, the page shows safety advice that changes every few seconds, in English or Hindi.
- Opening brush stroke, a headline word that changes, tilting cards, counting numbers, a scroll progress bar, buttons that press like stamps.
- Fonts served from this server, each with its licence (OFL 1.1): Instrument Serif, Instrument Sans, Tiro Devanagari Hindi. The page still loads nothing from other sites.
- Visitors who ask for reduced motion or data saving get a still page. Without WebGL the page works the same.

**Verdicts** (second audit)
- *No major warning signs* now needs a confirmation, no warning sign of any kind, nothing unconfirmed and nothing asked of the reader.
- Links to bare IP addresses, links written as "dot in", look-alike letters, `\` and `//` tricks, broken-up phone numbers, QR codes, Telegram and WhatsApp IDs, and bank account + IFSC are now recognised. New warning signs: `ip_address_link`, `obfuscated_link`.
- Text is normalised before matching: full-width and Devanagari digits, invisible characters, look-alike letters, `0TP`.
- More wordings of OTP, PIN and code requests in English, Hindi and Hinglish. "na/ना" after a request means "please", not "don't".
- Advice words ("helpline", "1930", "we never…") no longer switch off a threat or a money demand aimed at the reader.
- New patterns: blackmail by exposure, and "pay first" loans, prizes and jobs. "No registration fee" cancels only that fee.
- Text aimed at AI tools in a message makes Scamurai ignore the AI reader's scheme and organisation for that message.
- Fewer false alarms: delivery and login OTPs, safety advice quoting fraudsters, wifi passwords, "pin location", screen sharing in meetings, news of an arrest, a flat deposit.
- Official domains added: `amzn.in`, `fkrt.it`, `sbilife.co.in`, `hdfclife.com`, `icicilombard.com`, `.sbi`.

**Privacy**
- Removal of OTPs, PINs, CVVs, passwords, card, account, Aadhaar and PAN numbers now handles spaces, dots, dashes, Devanagari digits and many more phrasings.
- The AI's reading of a message is saved only with its report, so a cancelled check leaves nothing. Shorter retention applies to readings too.
- Deleted reports are overwritten in the database file.

**Server**
- **Changed:** a server reachable under a public name refuses to start without access tokens. A shared `SCAMURAI_ACCESS_TOKEN` must be at least 16 characters.
- Wrong tokens sent in a header are rate limited. Slow uploads are cut off after 20 s.
- The queue limit can't be passed by sending many requests at once. The daily AI limit can't be overshot.
- **Changed:** images over 4096×4096 are refused; decoding uses far less memory.
- `serve --host` accepts its own address. A malformed `Origin` gets 403, not 500.
- A check that fails before any search gives the daily credit back.
- Restore steps documented; the database is closed cleanly at shutdown.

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
