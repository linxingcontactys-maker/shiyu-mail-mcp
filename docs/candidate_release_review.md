# Candidate release review — Personal Email Connector / SHIYU Mail MCP

This is a private candidate review, not a release approval.

- [ ] Confirm GPL-3.0-or-later upstream source/attribution, exact upstream revision and local change history; preserve applicable notices and corresponding source obligations. Do not present this fork as the original upstream project.
- [ ] Test Docker build, filesystem ownership and healthcheck locally using a dedicated synthetic/test mailbox.
- [ ] Verify actual HTTPS reverse proxy configuration, trusted proxy boundary, external port isolation, authentication, OAuth callback exactness and key injection. Do not inspect or touch the unrelated business production instance for this candidate.
- [ ] Keep all send/write flags disabled for public beta; independently assess rate limits, human authorization and safety before enabling any write operations. OAuth integration still requests/stores IMAP and SMTP credentials, even when sending is disabled; consider a read-only credential flow before a broader beta.
- [ ] Check operational limits on large mailboxes/messages and concurrent requests; the existing IMAP list operation scans message summaries before sorting/deduplication. Do not claim resource-exhaustion protection or comprehensive penetration-test coverage.
- [ ] Review all release files for secrets; untracked history must not be imported. Verify final archive checksums, test outputs and dependencies; audit results can change over time. Run image/OS and full supply-chain scans separately.
- [ ] Obtain owner approval, then create a repository explicitly attributed to upstream; do not publish or submit applications automatically.
