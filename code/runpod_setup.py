"""Saves the S3 key for Runpod storage next to your Runpod sign-in (~/.runpod/config.toml). Nothing is shown or sent.
    uv run --no-sync --with "runpod>=2.5" python code/runpod_setup.py
Make the key at https://console.runpod.io/user/credentials, S3 API keys."""
import getpass; from runpod.cli.groups.config.functions import set_s3_keys
a=input('S3 access key (starts with user_): ').strip(); b=getpass.getpass('S3 secret (starts with rps_, stays hidden): ').strip()
if a and b: set_s3_keys(a,b); print('Saved.')
else: print('Nothing saved.')
