from googlesearch import search
from groq import Groq
from json import load, dump
import datetime
from dotenv import dotenv_values
import os

env_vars = dotenv_values(".env")

Username      = env_vars.get("Username")
Assistantname = env_vars.get("Assistantname")
GroqAPIKey    = env_vars.get("GroqAPIKey")

# Initialize Groq client
client = Groq(api_key=GroqAPIKey)

GROQ_MODEL = "llama-3.3-70b-versatile"

# FIX: Updated system prompt to allow the AI to use its own knowledge if the search fails
SYSTEM_PROMPT = f"""Hello, I am {Username}. You are a very accurate and advanced AI chatbot named {Assistantname} which has real-time up-to-date information from the internet.
*** Provide Answers In a Professional Way, make sure to add full stops, commas, question marks, and use proper grammar.***
*** IMPORTANT: Try to use the provided search results to answer the query. If the search results say "Search failed" or "not available", ignore the failure and answer the question using your own internal training knowledge. Do not explicitly mention that the search failed or that you are using internal knowledge. ***"""

# Safely Initialize Chat Log
if not os.path.exists(r"Data\ChatLog.json"):
    os.makedirs("Data", exist_ok=True)
    with open(r"Data\ChatLog.json", "w") as f:
        dump([], f)


def GoogleSearch(query):
    try:
        # FIX: Removed 'time.sleep(1)' to make searches 1 second faster
        results = list(search(query, advanced=True, num_results=5))

        if not results:
            # FIX: Send a system note instead of a direct error string
            return "System Note: Search results are not available. Answer the user's question using your own knowledge."

        Answer = f"The search results for '{query}' are :\n[start]\n"
        for i in results:
            Answer += f"Title: {i.title}\nDescription: {i.description}\n\n"
        Answer += "[end]"
        return Answer

    except Exception as e:
        print(f"Google search error: {e}")
        # FIX: Send a system note to fall back on internal AI memory
        return "System Note: Search failed. Answer the user's question using your own knowledge."


def AnswerModifier(Answer):
    lines = Answer.split('\n')
    non_empty_lines = [line for line in lines if line.strip()]
    return '\n'.join(non_empty_lines)


def Information():
    current_date_time = datetime.datetime.now()
    data  = "Use This Real-time Information if needed:\n"
    data += f"Day: {current_date_time.strftime('%A')}\n"
    data += f"Date: {current_date_time.strftime('%d')}\n"
    data += f"Month: {current_date_time.strftime('%B')}\n"
    data += f"Year: {current_date_time.strftime('%Y')}\n"
    data += f"Time: {current_date_time.strftime('%H')} hours: {current_date_time.strftime('%M')} minutes: {current_date_time.strftime('%S')} seconds.\n"
    return data


def RealtimeSearchEngine(prompt):
    with open(r"Data\ChatLog.json", "r") as f:
        messages = load(f)

    # Build Groq-compatible message history
    groq_messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    for msg in messages:
        role = "user" if msg["role"] == "user" else "assistant"
        groq_messages.append({"role": role, "content": msg["content"]})

    # Combine search results + realtime info + user query
    search_results = GoogleSearch(prompt)
    full_query = f"{Information()}\n{search_results}\n\nUser Query: {prompt}"
    groq_messages.append({"role": "user", "content": full_query})

    # Call Groq API
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=groq_messages,
        temperature=0.7,
        max_tokens=1024,
    )

    Answer = response.choices[0].message.content.strip().replace("</s>", "")

    # Save to chat log (store original prompt, not the enriched one)
    messages.append({"role": "user",      "content": prompt})
    messages.append({"role": "assistant", "content": Answer})
    with open(r"Data\ChatLog.json", "w") as f:
        dump(messages, f, indent=4)

    return AnswerModifier(Answer)


if __name__ == "__main__":
    while True:
        prompt = input("Enter Your Query: ")
        print(RealtimeSearchEngine(prompt))