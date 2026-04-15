import json
from json import load, dump
from dotenv import dotenv_values
import datetime
from groq import Groq
import os

# 1. Load environment variables
env_vars = dotenv_values(".env")

Username      = env_vars.get("Username")
Assistantname = env_vars.get("Assistantname")
GroqAPIKey    = env_vars.get("GroqAPIKey")

# Initialize Groq client
client = Groq(api_key=GroqAPIKey)

GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = f"""Hello, I am {Username}. You are a very accurate and advanced AI chatbot named {Assistantname} which also has real-time up-to-date information from the internet.
*** Do not tell time until I ask, do not talk too much, just answer the question.***
*** Reply in only English, even if the question is in Hindi, reply in English.***
*** Do not provide notes in the output, just answer the question and never mention your training data. ***
"""

# 2. Safely Initialize Chat Log (Will NOT erase existing history)
if not os.path.exists(r"Data\ChatLog.json"):
    os.makedirs("Data", exist_ok=True)
    with open(r"Data\ChatLog.json", "w") as f:
        dump([], f)


def RealtimeInformation():
    current_date_time = datetime.datetime.now()
    data  = "Please use this real-time information if needed:\n"
    data += f"Day: {current_date_time.strftime('%A')}\n"
    data += f"Date: {current_date_time.strftime('%d %B %Y')}\n"
    data += f"Time: {current_date_time.strftime('%H:%M:%S')}\n"
    return data


def AnswerModifier(Answer):
    """Cleans up the AI response by removing empty lines."""
    lines = Answer.split('\n')
    non_empty_lines = [line for line in lines if line.strip()]
    return '\n'.join(non_empty_lines)


def ChatBot(Query):
    """Sends the query to Groq and returns the cleaned AI response."""
    try:
        # Reload log to ensure sync
        with open(r"Data\ChatLog.json", "r") as f:
            messages = load(f)

        # Build Groq-compatible message history
        groq_messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        for msg in messages:
            role = "user" if msg["role"] == "user" else "assistant"
            groq_messages.append({"role": role, "content": msg["content"]})

        # Append real-time info + current query
        full_query = f"{RealtimeInformation()}\nUser Query: {Query}"
        groq_messages.append({"role": "user", "content": full_query})

        # Call Groq API
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=groq_messages,
            temperature=0.7,
            max_tokens=1024,
        )

        Answer = response.choices[0].message.content.replace("</s>", "")

        # Save the interaction (store original query, not the one with realtime info)
        messages.append({"role": "user",      "content": Query})
        messages.append({"role": "assistant", "content": Answer})
        with open(r"Data\ChatLog.json", "w") as f:
            dump(messages, f, indent=4)

        return AnswerModifier(Answer)

    except Exception as e:
        print(f"Error: {e}")
        return "An error occurred, please try again."


if __name__ == "__main__":
    while True:
        user_input = input("Enter Your Question: ")
        if user_input.lower() in ["exit", "quit"]:
            break
        response = ChatBot(user_input)
        print(f"\n{Assistantname}: {response}\n")