# test_groq.py
from dotenv import load_dotenv
from langchain_groq import ChatGroq

# loads .env file and sets environment variables
load_dotenv()

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0
)

response = llm.invoke("Say hello in one sentence")
print(response.content)