# Local media library

Licensed stock, editorial and archival files the Archivist can use. Each file gets an entry in
`library.json`; the license fields go straight into the rights ledger, so only list files whose
license you have checked on the source page (`"verified": true`).

```json
[
  {
    "file": "editorial/united-parked-2020.jpg",
    "title": "United aircraft parked at Victorville, 2020",
    "tags": ["united", "airlines", "parked", "storage", "2020", "aircraft"],
    "kinds": ["editorial"],
    "source_name": "Getty Images",
    "source_url": "https://www.gettyimages.com/detail/...",
    "license_type": "editorial",
    "license_detail": "Editorial use, standard license, order #...",
    "attribution_text": null,
    "verified": true
  }
]
```

`license_type` is one of: public_domain, cc0, cc_by, cc_by_sa, stock_subscription, stock_per_item,
editorial, fair_use_commentary. cc_by / cc_by_sa need `attribution_text` (it is added to the
on-screen credit and the description).
