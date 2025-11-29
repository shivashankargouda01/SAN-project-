@echo off
REM Helper: initialize repo (if needed) and push to provided remote
REM Edit REMOTE_URL below if you want to use SSH or a different HTTPS URL
set REMOTE_URL=https://github.com/shivashankargouda01/SAN-project-.git

cd /d "%~dp0.."

echo Working directory: %CD%

REM initialize if not a repo
if not exist .git\HEAD (
  echo Initializing new git repository...
  git init
  git add --all
  git commit -m "Initial commit - STsCache prototype"
) else (
  echo Git repository already initialized.
)

REM ensure remote is configured
git remote remove origin 2>nul
git remote add origin %REMOTE_URL%

echo Setting branch to main and pushing to origin...
git branch -M main

echo About to push. If authentication is required, you will be prompted now.

git push -u origin main

if %ERRORLEVEL% neq 0 (
  echo Push failed. You may need to authenticate, pull remote history, or resolve conflicts.
  echo To merge remote changes and retry:
  echo   git fetch origin
  echo   git merge origin/main --allow-unrelated-histories
  echo   git push origin main
) else (
  echo Push succeeded.
)
pause
