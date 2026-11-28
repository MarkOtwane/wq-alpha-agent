# # Option C - fully local via Ollama, no key and no rate limits.
# #   WQ_LLM_PROVIDER=ollama
# #   WQ_LLM_API_BASE=http://localhost:11434/api
# #   WQ_LLM_MODEL=qwen2.5:7b-instruct

# # Optional OpenRouter attribution headers.
# WQ_LLM_SITE_URL=
# WQ_LLM_SITE_NAME=

# # ------------------------------------------------------------------------- Testing
# # Point at a JSON file to replay a canned result instead of calling BRAIN.
# # Lets you exercise the whole loop without spending simulation quota.
# WQ_BRAIN_MOCK_RESULT_PATH=




# command to run on command
# virtual_enviroment =  source .venv/bin/activate
# cmd= wq-agent loop --candidate-count 1 --max-iterations 0
# cmd1 =  wq-agent loop --candidate-count 1 --max-iterations 1