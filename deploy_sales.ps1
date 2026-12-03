# Deploys the Reo.Dev campaign center (sales_app.py) as its own Vercel project ("reodev-sales"). Run from the repository folder after committing.
# First run: Vercel asks you to log in and to confirm the project name. Then set the secrets once (see the end of this file).
$repo = $PSScriptRoot
$dir = Join-Path $env:TEMP "reodev-sales"
git -C $repo archive HEAD --format=zip -o "$env:TEMP\src-sales.zip"
New-Item -ItemType Directory -Force $dir | Out-Null
Expand-Archive "$env:TEMP\src-sales.zip" $dir -Force
Set-Content -Path (Join-Path $dir "app.py") -Value "from sales_app import app  # the sales site's entry point" -Encoding utf8
Set-Location $dir
npx -y vercel deploy --prod --yes
Set-Location $repo
# Secrets, once, in the Vercel project (Settings -> Environment Variables) or with the CLI inside $dir:
#   npx vercel env add DATABASE_URL production      (paste the same Neon address the other two sites use)
#   npx vercel env add SALES_PASSWORD production    (the shared team password: strongly recommended, the site lists named contacts)
#   npx vercel env add SECRET_KEY production        (any long random string)
# Then run this script again so the deployment picks them up.
