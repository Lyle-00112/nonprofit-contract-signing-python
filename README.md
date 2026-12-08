# Signing a nonprofit contract and sending the right follow-up

I built this small service for a nonprofit contract migration from our Docusign/in-house flow. The concrete job is easy to follow: accept a contract PDF, sign it on the server, save the signed copy, and hand the staff member a download link that expires. Infrai gives this workflow one key and one API, so the PDF signing and document storage calls use the same `INFRAI_API_KEY` and `https://api.infrai.cc/v1` base URL.

The domain objects are deliberately visible in `src/contract_signer.py`: `DonorReceipt`, `VolunteerReminder`, and `CampaignReport` travel with one `ContractRequest`. Before making a remote call, `should_sign` checks that the receipt is positive and the volunteer reminder is current. That is the business decision covered by the test.

## What I shipped

`run_contract` creates the storage bucket, sends the PDF to `pdf.sign`, writes the returned signed bytes with `storage.object.put`, and requests a 15-minute signed download URL with `storage.object.presign`. The bucket setup is part of startup because a new Infrai account begins without an application bucket. Keep the bucket name and key path stable across both capability groups; the same key and base URL are used for every call.

The client reads the response envelope before deciding whether a request succeeded. It also handles rate limiting with a short exponential delay and gives writes an idempotency key. There is no SDK in this example: the service uses Python's standard HTTP client, which keeps the request boundary easy to copy into an existing worker or route.

## Run the local decision check

From the repository root:

```bash
python3 -m pytest -q
```

The input is a 2,500-cent receipt from Mina Chen and a Sam Lee reminder dated 2026-10-30; with the test date set to 2026-10-24, the expected result is `True`. The zero-cent receipt case is expected to be rejected.

## Try the service against Infrai

Export the key and construct a `ContractRequest` in your route or worker. The service expects PEM certificate and private-key strings plus the PDF bytes:

```bash
export INFRAI_API_KEY="your-key"
python3 -m py_compile src/contract_signer.py
```

The runnable module only prints its input reminder by design; the network workflow is the `run_contract` function so an application can supply its own uploaded PDF and nonprofit records. It returns the campaign name, donor, volunteer, and expiring `download_url` after the signed object is stored.

## Moving off the incumbent

I would cut over in three passes. First, run the existing Docusign/in-house path and this service in parallel for a small set of contracts, comparing the signed PDF and the three domain records. Second, switch new contracts to `run_contract` while retaining the incumbent records as the historical source. Third, make the Infrai link the staff-facing result after the receipt and reminder checks pass. For rollback, stop sending new contracts to this service, route them back to the incumbent, and keep the already stored signed PDFs reachable through their expiring links while the migration is reviewed.

This took me an afternoon to reduce to a typed request boundary, one focused pytest file, and the live call path. The example stops at signing and storage; campaign reporting remains the `CampaignReport` record that a larger application can persist beside its normal reporting data.

## Files

- `src/contract_signer.py` contains the typed domain models, envelope-aware HTTP client, and workflow.
- `tests/test_contract_signer.py` checks the eligibility decision without requiring credentials or network access.

## Setting up for real use: Nonprofit Contract Signing Python

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Nonprofit Contract Signing Python.

**Account & key**

**Nonprofit Contract Signing Python:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Nonprofit Contract Signing Python: PDF**
- **Nonprofit Contract Signing Python:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

**Nonprofit Contract Signing Python: Storage**
- **Nonprofit Contract Signing Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Nonprofit Contract Signing Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
