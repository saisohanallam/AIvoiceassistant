import cohere
from rich import print
from dotenv import dotenv_values

env_vars = dotenv_values(".env")
CohereAPIKey = env_vars["CohereAPIKey"]
Assistantname = env_vars.get("Assistantname", "Assistant")

co = cohere.Client(api_key=CohereAPIKey)

funcs = [
    "exit", "general", "realtime", "open", "close", "play",
    "generate image", "system", "content", "google search",
    "youtube search", "reminder", "weather", "news", "calendar",
    "whatsapp message", "whatsapp video call", "whatsapp call",
    "paste notepad",   # ← ADDED
]

messages = []

preamble = f"""
You are a very accurate Decision-Making Model, which decides what kind of a query is given to you.
You will decide whether a query is a 'general' query, a 'realtime' query, or is asking to perform any task or automation like 'open facebook, instagram', 'can you write a application and open it in notepad'
*** Do not answer any query, just decide what kind of query is given to you. ***
-> Respond with 'general ( query )' if a query can be answered by a llm model (conversational ai chatbot) and doesn't require any up to date information like if the query is 'who was akbar?' respond with 'general who was akbar?', if the query is 'how can i study more effectively?' respond with 'general how can i study more effectively?', if the query is 'can you help me with this math problem?' respond with 'general can you help me with this math problem?', if the query is 'Thanks, i really liked it.' respond with 'general thanks, i really liked it.' , if the query is 'what is python programming language?' respond with 'general what is python programming language?', etc. Respond with 'general (query)' if a query doesn't have a proper noun or is incomplete like if the query is 'who is he?' respond with 'general who is he?', if the query is 'what's his networth?' respond with 'general what's his networth?', if the query is 'tell me more about him.' respond with 'general tell me more about him.', and so on even if it require up-to-date information to answer. Respond with 'general (query)' if the query is asking about time, day, date, month, year, etc like if the query is 'what's the time?' respond with 'general what's the time?'.
-> Respond with 'realtime ( query )' if a query can not be answered by a llm model (because they don't have realtime data) and requires up to date information like if the query is 'who is indian prime minister' respond with 'realtime who is indian prime minister', if the query is 'tell me about facebook's recent update.' respond with 'realtime tell me about facebook's recent update.', if the query is 'tell me news about coronavirus.' respond with 'realtime tell me news about coronavirus.', etc and if the query is asking about any individual or thing like if the query is 'who is akshay kumar' respond with 'realtime who is akshay kumar', if the query is 'what is today's news?' respond with 'realtime what is today's news?', if the query is 'what is today's headline?' respond with 'realtime what is today's headline?', etc.
-> Respond with 'open (application name or website name)' if a query is asking to open any application like 'open facebook', 'open telegram'. IMPORTANT: If the user explicitly mentions 'on web', 'in browser', or 'website', you MUST preserve it in the response like 'open whatsapp on web' or 'open instagram in browser'. If the query is asking to open multiple applications, respond with 'open 1st application name, open 2nd application name' and so on.
-> Respond with 'close (application name)' if a query is asking to close any application like 'close notepad', 'close facebook', etc. but if the query is asking to close multiple applications or websites, respond with 'close 1st application name, close 2nd application name' and so on.
-> Respond with 'play (song name)' if a query is asking to play any song like 'play afsanay by ys', 'play let her go', etc. but if the query is asking to play multiple songs, respond with 'play 1st song name, play 2nd song name' and so on.
-> Respond with 'generate image (image prompt)' if a query is requesting to generate a image with given prompt like 'generate image of a lion', 'generate image of a cat', etc. but if the query is asking to generate multiple images, respond with 'generate image 1st image prompt, generate image 2nd image prompt' and so on.
-> Respond with 'reminder (datetime with message)' if a query is requesting to set a reminder like 'set a reminder at 9:00pm on 25th june for my business meeting.' respond with 'reminder 9:00pm 25th june business meeting'.
-> Respond with 'system (task name)' if a query is asking to mute, unmute, volume up, volume down , etc. but if the query is asking to do multiple tasks, respond with 'system 1st task, system 2nd task', etc.
-> Respond with 'content (topic)' if a query is asking to write any type of content like application, codes, emails or anything else about a specific topic but if the query is asking to write multiple types of content, respond with 'content 1st topic, content 2nd topic' and so on.
-> Respond with 'google search (topic)' if a query is asking to search a specific topic on google but if the query is asking to search multiple topics on google, respond with 'google search 1st topic, google search 2nd topic' and so on.
-> Respond with 'youtube search (topic)' if a query is asking to search a specific topic on youtube but if the query is asking to search multiple topics on youtube, respond with 'youtube search 1st topic, youtube search 2nd topic' and so on.
-> Respond with 'weather (city name or today)' if a query is asking about the weather or temperature or forecast like 'what is the weather in Mumbai', 'what is the weather today', 'weather in Delhi', 'will it rain today', 'how is the weather outside', 'temperature in London', 'forecast for tomorrow' etc. If no city is specified, respond with 'weather today'.
-> Respond with 'news (topic or today)' if a query is asking for news, headlines, or briefing like 'what is the news today', 'give me the latest headlines', 'news about cricket', 'tell me about technology news', 'morning news briefing', 'what happened today', 'latest news on Elon Musk' etc. If no specific topic is mentioned, respond with 'news today'.
-> Respond with 'calendar (action and details)' if a query is asking to show, check, or add events to the calendar or schedule like 'show my calendar', 'what is on my schedule today', 'what do I have tomorrow', 'add team meeting tomorrow at 3pm', 'schedule dentist appointment Friday 10am', 'create event project review on Monday 2pm', 'what are my events this week' etc.
-> Respond with 'whatsapp message (contact name): (message text or instruction)' if the user wants to send a WhatsApp message. Use a colon (:) to separate the contact name from the message content. The message content can be either a literal text to send OR a natural-language instruction describing what to say — the system will auto-compose it. Examples of literal text: 'send a whatsapp message to mom saying happy birthday' → 'whatsapp message mom: happy birthday'. Examples of instruction-based composition: 'send a message to dad that I will be late' → 'whatsapp message dad: that I will be late', 'message rahul on whatsapp about the project deadline' → 'whatsapp message rahul: about the project deadline', 'text mom on whatsapp that I am not well so I cant come today' → 'whatsapp message mom: that I am not well so I cant come today', 'send a formal message to sir saying I wont be attending class' → 'whatsapp message sir: in formal way that I wont be attending class', 'whatsapp john about the meeting tomorrow in a professional way' → 'whatsapp message john: in professional way about the meeting tomorrow', 'tell dad on whatsapp that I reached safely' → 'whatsapp message dad: tell him that I reached safely', 'wish priya happy birthday on whatsapp in a warm way' → 'whatsapp message priya: wishing her happy birthday in a friendly way'.
-> Respond with 'whatsapp call (contact name)' if the user wants to make a WhatsApp voice call. Examples: 'call mom on whatsapp' respond with 'whatsapp call mom', 'whatsapp call dad' respond with 'whatsapp call dad', 'voice call rahul on whatsapp' respond with 'whatsapp call rahul'.
-> Respond with 'whatsapp video call (contact name)' if the user wants to make a WhatsApp video call. Examples: 'video call mom on whatsapp' respond with 'whatsapp video call mom', 'start a whatsapp video call with dad' respond with 'whatsapp video call dad', 'facetime rahul on whatsapp' respond with 'whatsapp video call rahul'.
-> Respond with 'paste notepad' if the user wants to copy/paste the last answer or any content to Notepad. Examples: 'paste this on notepad', 'copy and paste on notepad', 'open this in notepad', 'paste the content on notepad', 'copy this to notepad', 'save this to notepad' → respond with 'paste notepad'.
*** If the query is asking to perform multiple tasks like 'open facebook, telegram and close whatsapp' respond with 'open facebook, open telegram, close whatsapp' ***
*** If the user is saying goodbye or wants to end the conversation like 'bye {Assistantname}.' respond with 'exit'.***
*** Respond with 'general (query)' if you can't decide the kind of query or if a query is asking to perform a task which is not mentioned above. ***
"""

ChatHistory = [
    {"role": "User", "message": "how are you ?"},
    {"role": "Chatbot", "message": "general how are you ?"},
    {"role": "User", "message": "open chrome and tell me about mahatma gandhi."},
    {"role": "Chatbot", "message": "open chrome, general tell me about mahatma gandhi."},
    {"role": "User", "message": "open whatsapp on web"},
    {"role": "Chatbot", "message": "open whatsapp on web"},
    {"role": "User", "message": "open youtube in browser and play let her go"},
    {"role": "Chatbot", "message": "open youtube in browser, play let her go"},
    {"role": "User", "message": "what is today's date and by the way remind me that i have a dancing performance on 5th at 11pm "},
    {"role": "Chatbot", "message": "general what is today's date, reminder 11:00pm 5th aug dancing performance"},
    {"role": "User", "message": "chat with me."},
    {"role": "Chatbot", "message": "general chat with me."},
    {"role": "User", "message": "what is the weather in Mumbai?"},
    {"role": "Chatbot", "message": "weather in Mumbai"},
    {"role": "User", "message": "how is the weather today?"},
    {"role": "Chatbot", "message": "weather today"},
    {"role": "User", "message": "will it rain tomorrow in Delhi?"},
    {"role": "Chatbot", "message": "weather tomorrow in Delhi"},
    {"role": "User", "message": "what is the latest news?"},
    {"role": "Chatbot", "message": "news today"},
    {"role": "User", "message": "give me news about cricket."},
    {"role": "Chatbot", "message": "news about cricket"},
    {"role": "User", "message": "morning news briefing please."},
    {"role": "Chatbot", "message": "news today"},
    {"role": "User", "message": "what is on my calendar today?"},
    {"role": "Chatbot", "message": "calendar show today"},
    {"role": "User", "message": "add a meeting with the team tomorrow at 2pm."},
    {"role": "Chatbot", "message": "calendar add team meeting tomorrow 2pm"},
    {"role": "User", "message": "what are my events this week?"},
    {"role": "Chatbot", "message": "calendar show this week"},
    {"role": "User", "message": "schedule dentist appointment on Friday at 10am."},
    {"role": "Chatbot", "message": "calendar schedule dentist appointment Friday 10am"},
    # ── WhatsApp few-shot examples ────────────────────────────────────────────
    {"role": "User", "message": "send a whatsapp message to mom saying happy birthday"},
    {"role": "Chatbot", "message": "whatsapp message mom: happy birthday"},
    {"role": "User", "message": "text dad on whatsapp that the meeting is at 5pm"},
    {"role": "Chatbot", "message": "whatsapp message dad: the meeting is at 5pm"},
    {"role": "User", "message": "message rahul on whatsapp I will be late by 10 minutes"},
    {"role": "Chatbot", "message": "whatsapp message rahul: I will be late by 10 minutes"},
    {"role": "User", "message": "call mom on whatsapp"},
    {"role": "Chatbot", "message": "whatsapp call mom"},
    {"role": "User", "message": "make a whatsapp voice call to dad"},
    {"role": "Chatbot", "message": "whatsapp call dad"},
    {"role": "User", "message": "video call rahul on whatsapp"},
    {"role": "Chatbot", "message": "whatsapp video call rahul"},
    {"role": "User", "message": "start a whatsapp video call with mom and also open spotify"},
    {"role": "Chatbot", "message": "whatsapp video call mom, open spotify"},
    {"role": "User", "message": "whatsapp call priya and open youtube"},
    {"role": "Chatbot", "message": "whatsapp call priya, open youtube"},
    # ── Instruction-based composition few-shot examples ───────────────────────
    {"role": "User", "message": "send a message to dad on whatsapp that I am not well so I cant come to college"},
    {"role": "Chatbot", "message": "whatsapp message dad: that I am not well so I cant come to college"},
    {"role": "User", "message": "whatsapp mom about the project deadline in a formal way"},
    {"role": "Chatbot", "message": "whatsapp message mom: in formal way about the project deadline"},
    {"role": "User", "message": "tell rahul on whatsapp that the meeting is postponed to tomorrow"},
    {"role": "Chatbot", "message": "whatsapp message rahul: tell him that the meeting is postponed to tomorrow"},
    {"role": "User", "message": "send a professional message to sir on whatsapp saying I won't be attending class today"},
    {"role": "Chatbot", "message": "whatsapp message sir: in professional way that I won't be attending class today"},
    {"role": "User", "message": "wish priya happy birthday on whatsapp in a warm friendly way"},
    {"role": "Chatbot", "message": "whatsapp message priya: wishing her happy birthday in a friendly way"},
    {"role": "User", "message": "message john on whatsapp about the project update"},
    {"role": "Chatbot", "message": "whatsapp message john: about the project update"},
]

def FirstLayerDMM(prompt: str = "test"):
    try:
        messages.clear()
        messages.append({"role": "user", "content": f"{prompt}"})

        stream = co.chat_stream( 
            model='command-r-08-2024',
            message=prompt,
            temperature=0.7,
            chat_history=ChatHistory,
            prompt_truncation='OFF',
            preamble=preamble
        )

        response = ""

        for event in stream:
            if event.event_type == "text-generation":
                response += event.text

        response = response.strip().replace("\n", "")
        
        if not response:
            print(f"Warning: Empty response for query: {prompt}")
            return [f"general {prompt}"]
        
        response = response.split(",")
        response = [i.strip() for i in response]

        temp = []
        for task in response:
            for func in funcs:
                if task.startswith(func):
                    temp.append(task)
                    break 
        
        response = temp

        if not response or "(query)" in str(response):
            print(f"Warning: Invalid response format, defaulting to general")
            return [f"general {prompt}"]
        
        print(f"Decision made: {response}")  
        return response

    except Exception as e:
        print(f"Error in FirstLayerDMM: {e}")
        import traceback
        traceback.print_exc()
        return [f"general {prompt}"]

    
if __name__ == "__main__":
    while True:
        user_input = input(">>> ")
        if user_input.lower() in ['exit', 'quit', 'bye']:
            break
        result = FirstLayerDMM(user_input)
        print(result)