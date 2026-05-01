# Notion-backed issues

`POST /issues` uses Supabase bearer-token auth and keeps the Notion API key
server-side. `GET /issues` is public and returns a redacted issue list without
submitter user IDs or emails.

Required environment variables:

```env
NOTION_API_KEY=secret_xxx
NOTION_ISSUES_DATA_SOURCE_ID=3532d3a4-4f84-80c2-95c3-000b33a44228
NOTION_VERSION=2026-03-11
```

The Notion data source needs a title property. Other properties are optional and
are written/read when present:

- `Description` rich text
- `Status` status or select
- `Severity` select or status
- `Source` select or status
- `User ID` rich text
- `User Email` email or rich text
- `App Version` rich text
- `Platform` select, status, or rich text
- `Metadata` rich text

If your data source uses different names, configure optional overrides:

```env
NOTION_ISSUES_TITLE_PROPERTY=Name
NOTION_ISSUES_DESCRIPTION_PROPERTY=Details
NOTION_ISSUES_STATUS_PROPERTY=Status
NOTION_ISSUES_SEVERITY_PROPERTY=Priority
NOTION_ISSUES_SOURCE_PROPERTY=Source
NOTION_ISSUES_USER_ID_PROPERTY=Supabase User ID
NOTION_ISSUES_USER_EMAIL_PROPERTY=Email
NOTION_ISSUES_APP_VERSION_PROPERTY=Version
NOTION_ISSUES_PLATFORM_PROPERTY=Platform
NOTION_ISSUES_METADATA_PROPERTY=Context
```
