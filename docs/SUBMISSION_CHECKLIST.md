# OpenAI Build Week Submission Checklist

Deadline: July 21, 2026 at 5:00 PM Pacific Time.

## Automated repository checks

- [x] Working Developer Tools project
- [x] English README with setup and testing instructions
- [x] Supported platforms documented
- [x] Sample task contract, corrupted state, and safe action
- [x] Judge-ready demo that does not require rebuilding
- [x] Codex and GPT-5.6 collaboration documented
- [x] Dated incremental Git history
- [x] Public license
- [x] Full regression suite
- [x] Release audit command

Run:

```bash
python3 -m app.release_audit
python3 -m unittest discover -s tests -v
```

## Manual submission checks

- [ ] Run `/feedback` in the primary Codex project thread and copy the Session ID
  into the Devpost submission form.
- [ ] Push the final commits to the repository URL used in the submission.
- [ ] If the repository is private, share it with `testing@devpost.com` and
  `build-week-event@openai.com`.
- [ ] Record an English voiceover using `docs/DEMO_SCRIPT.md`.
- [ ] Keep the finished video under three minutes.
- [ ] Upload the video to YouTube as Public and verify it in a signed-out window.
- [ ] Confirm the video clearly covers the working product, Codex, and GPT-5.6.
- [ ] Add the public YouTube URL and repository URL to Devpost.
- [ ] Select the Developer Tools category.
- [ ] Paste the English submission copy from `docs/DEVPOST_SUBMISSION.md`.
- [ ] Test every submitted link from a signed-out/private browser window.
- [ ] Submit before the deadline and save confirmation screenshots.

## Final privacy and IP review

- [ ] Repository, README, video, screenshots, and Devpost text contain only the
  public Vera Continuity project.
- [ ] No credentials, tokens, private links, personal email addresses, or local
  absolute paths are visible.
- [ ] No unlicensed music, logos, screenshots, or third-party copyrighted assets
  appear in the video.
