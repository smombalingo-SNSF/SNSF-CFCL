name: Déployer le site SNSF-CFCL

on:
  push:
    branches: [main]
  schedule:
    - cron: "0 3 * * *"   # tous les jours à 03:00 UTC
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Assembler le site
        run: |
          mkdir -p _site/data
          cp index.html _site/
          cp -r data/. _site/data/ 2>/dev/null || true
      - name: Instantané des données GeoCFCL
        continue-on-error: true   # en cas d'échec, le site est déployé avec les données déjà présentes
        run: |
          pip install shapely
          CFCL_OUT=_site/data/cfcl_api.json python scripts/update_cfcl.py
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: _site
      - id: deployment
        uses: actions/deploy-pages@v4
