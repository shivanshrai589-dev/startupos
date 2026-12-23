# StartupOS v1

A ₹0-first founder dashboard with a cloud-scheduled public market-signal collector.

## What it does
- Opportunity scoring using the StartupOS 100-point rubric
- Customer interview and buying-signal log
- Customer and MRR tracker
- Daily public RSS market signals collected by GitHub Actions
- Browser-local storage for your manually entered records

## Important limitations
- RSS headlines are market signals, not proof of demand or willingness to pay.
- The dashboard stores manually entered data in the current browser's localStorage. Export backups regularly.
- GitHub Actions does not call Claude. Claude.ai Free has no supported free API endpoint for this workflow.
- The scheduled collector fetches public RSS feeds; it does not scrape private groups, contact prospects, or make purchases.

## Deploy in GitHub Pages
1. Create a new **public** GitHub repository named `startupos`.
2. Upload all files in this folder, including `.github/workflows/market-radar.yml`.
3. In repository Settings → Pages, choose **Deploy from a branch**, select `main` and `/ (root)`, then Save.
4. In Actions, enable workflows if prompted.
5. Open Actions → StartupOS Market Radar → Run workflow once.
6. After it completes, open the Pages URL shown in Settings → Pages.
7. Keep the repository public to use standard GitHub-hosted Actions runners without consuming private-repository minutes. Review GitHub's current usage policies.

## Local preview on Mac
From this folder run:
```bash
python3 -m http.server 8000
```
Then open http://localhost:8000

## Use Claude.ai Free
Open Claude.ai and paste the contents of `CLAUDE_RESEARCH_PROMPT.md`, then attach/export the market signal JSON or paste selected headlines. Claude can analyse them manually within its free usage limits. Do not put API keys or passwords in the repository.

## Backups
Use Export backup in the dashboard. Save the downloaded JSON somewhere safe. Browser data does not automatically sync across devices.
