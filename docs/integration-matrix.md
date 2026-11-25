# Integration matrix

| Provider | Intended role | Current package state | Required next step |
|---|---|---|---|
| Apify | Authorized source discovery | Adapter boundary only | Implement actor-specific schema and webhook/polling limits |
| OpenRouter | Caption/hashtag drafts | Configuration placeholder | Add prompt templates, moderation, cost limits and structured output |
| Google Sheets | Legacy queue import/export | Not wired to routes | Add per-client OAuth and mapping migration |
| Google Drive | Authorized media retrieval | Not wired | Add OAuth scopes and file permission checks |
| YouTube | Video publishing | Provider boundary only | Official OAuth, resumable upload, quota and app verification |
| Facebook | Page video publishing | Provider boundary only | Meta app review, Page permissions and token vault |
| Instagram | Reels publishing | Provider boundary only | Professional account eligibility, publishing permissions and media URL hosting |
| Telegram | Operator alerts | Config placeholder | Bot setup, per-agency destination and notification preferences |
| S3-compatible storage | Media assets | Config placeholder | Private bucket, signed URLs, lifecycle and encryption |

No adapter should pretend an upload succeeded when a provider call has not occurred.
