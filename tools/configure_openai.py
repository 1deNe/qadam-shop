"""Save an OpenAI API key locally without echoing it or including it in shell history."""
from getpass import getpass
from pathlib import Path
from dotenv import set_key

env_file = Path(__file__).resolve().parents[1]/'.env'
key = getpass('OpenAI API key (hidden): ').strip()
if not key or key in ('ollama','your-key'):
    raise SystemExit('A real API key is required. No changes made.')
env_file.touch(exist_ok=True)
set_key(str(env_file),'LLM_BASE_URL','https://api.openai.com/v1')
set_key(str(env_file),'LLM_MODEL','gpt-4.1-mini')
set_key(str(env_file),'LLM_API_KEY',key)
print('OpenAI configuration saved to local .env. Key was not printed. Restart the Django server.')
