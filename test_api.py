from openai import OpenAI
import os

try:
    c = OpenAI(base_url="https://router.huggingface.co/v1", api_key=os.environ["HF_TOKEN"])
    c.models.list()
    print("SUCCESS")
except Exception as e:
    import traceback
    traceback.print_exc()
