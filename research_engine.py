import os
import re
from dotenv import load_dotenv
from google import genai
from ddgs import DDGS


# ==========================================
# 1. LOAD ENVIRONMENT VARIABLES
# ==========================================

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

# You can change the model in your .env file.
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

if not API_KEY:
    raise ValueError(
        "GEMINI_API_KEY not found. Please add it to your .env file."
    )

client = genai.Client(api_key=API_KEY)


# ==========================================
# 2. SEARCH INTENT DETECTION
# ==========================================

def should_search(question):

    question_lower = question.lower().strip()

    # Phrases that usually require current information
    search_phrases = [
        "latest",
        "most recent",
        "recent developments",
        "recent updates",
        "current",
        "currently",
        "as of today",
        "right now",
        "today",
        "yesterday",
        "tomorrow",
        "this week",
        "this month",
        "this year",
        "latest news",
        "breaking news",
        "new release",
        "new releases",
        "released",
        "launch",
        "launched",
        "upcoming",
        "price today",
        "current price",
        "stock price",
        "market price",
        "weather",
        "2026",
        "2027"
    ]

    # Search if a current-information phrase is present
    for phrase in search_phrases:
        if phrase in question_lower:
            return "SEARCH"

    # General questions that usually don't need web search
    direct_patterns = [
        "what is",
        "what are",
        "who is",
        "who are",
        "what does",
        "what do",
        "explain",
        "define",
        "meaning of",
        "difference between",
        "how does",
        "how do",
        "why is",
        "why are",
        "how to",
        "write a program",
        "write code",
        "solve this",
        "calculate"
    ]

    for pattern in direct_patterns:
        if question_lower.startswith(pattern):
            return "NO_SEARCH"

    # Default: use Gemini directly for other questions.
    return "NO_SEARCH"


# ==========================================
# 3. WEB SEARCH
# ==========================================

def search_web(query):

    try:
        print(f"Searching the web for: {query}")

        with DDGS(timeout=15) as ddgs:

            results = ddgs.text(
                query,
                max_results=8
            )

            return list(results)

    except Exception as error:

        print(f"Web search error: {error}")

        return []


# ==========================================
# 4. CLEAN SEARCH RESULTS
# ==========================================

def clean_results(results):

    unique_results = []
    seen_urls = set()

    for result in results:

        if not isinstance(result, dict):
            continue

        url = result.get("href", "").strip()

        if not url:
            continue

        # Avoid duplicate URLs
        normalized_url = url.rstrip("/").lower()

        if normalized_url in seen_urls:
            continue

        seen_urls.add(normalized_url)

        unique_results.append({
            "title": result.get("title") or "Untitled source",
            "href": url,
            "body": result.get("body") or "No description available."
        })

    return unique_results


# ==========================================
# 5. PREPARE RESEARCH DATA
# ==========================================

def prepare_research_data(results):

    research_data = []

    for index, result in enumerate(results, start=1):

        title = result.get("title", "Untitled source")
        url = result.get("href", "")
        description = result.get("body", "")

        source_text = f"""
SOURCE {index}

Title: {title}

URL: {url}

Description:
{description}
"""

        research_data.append(source_text)

    return "\n\n".join(research_data)


# ==========================================
# 6. GENERATE ANSWER
# ==========================================

def generate_answer(question, search_results=None):

    # --------------------------------------
    # CASE 1: WEB SEARCH RESULTS AVAILABLE
    # --------------------------------------

    if search_results:

        research_data = prepare_research_data(
            search_results
        )

        prompt = f"""
You are ResearchAI, an AI-powered research assistant.

USER QUESTION:
{question}

WEB SEARCH RESULTS:
{research_data}

YOUR TASK:

Answer the user's question using the supplied search results.

IMPORTANT RULES:

1. Read and understand all relevant search results.
2. Give a clear, well-organized answer.
3. Use simple and professional English.
4. Prioritize relevant and recent information.
5. Do not invent facts, statistics, dates, or events.
6. Do not invent sources or URLs.
7. Add citations like [Source 1] after claims supported by a result.
8. Use only the source numbers provided above.
9. If sources disagree, explain the disagreement.
10. If the results do not contain enough information, clearly mention that.
11. Do not claim that you independently verified a source.
12. End with a short conclusion when appropriate.

Write the answer in Markdown.
"""

    # --------------------------------------
    # CASE 2: NO SEARCH RESULTS
    # --------------------------------------

    elif search_results == []:

        prompt = f"""
You are ResearchAI, an AI research assistant.

USER QUESTION:
{question}

A web search was attempted, but no usable results were found.

Instructions:

1. Do not pretend that web research was successful.
2. Do not invent recent events, dates, prices, or news.
3. Explain that current information could not be verified.
4. If useful, provide general background knowledge.
5. Clearly separate background knowledge from unverified current information.
6. Suggest checking reliable, up-to-date sources.

Use simple and clear English.
Write in Markdown.
"""

    # --------------------------------------
    # CASE 3: GENERAL QUESTION
    # --------------------------------------

    else:

        prompt = f"""
You are ResearchAI, a helpful AI assistant.

USER QUESTION:
{question}

Answer the question directly using your knowledge.

Instructions:

1. Explain the concept in simple language.
2. Be accurate and relevant.
3. Use examples when helpful.
4. For programming questions, explain the logic step by step.
5. Do not unnecessarily mention web searching.
6. Do not invent facts.

Write the answer in Markdown.
"""

    # Call Gemini
    response = client.interactions.create(
        model=MODEL_NAME,
        input=prompt
    )

    answer = response.output_text

    if not answer:
        return "Sorry, I could not generate an answer. Please try again."

    return answer.strip()


# ==========================================
# 7. MAIN RESEARCH FUNCTION
# ==========================================

def research_question(question):

    question = question.strip()

    if not question:
        return {
            "decision": "NO_SEARCH",
            "answer": "Please enter a question.",
            "sources": []
        }

    # Step 1: Decide whether web search is needed
    decision = should_search(question)

    # --------------------------------------
    # SEARCH-BASED RESEARCH
    # --------------------------------------

    if decision == "SEARCH":

        # Step 2: Search the web
        results = search_web(question)

        # Step 3: Remove duplicate and invalid results
        results = clean_results(results)

        # Step 4: Generate answer using results
        answer = generate_answer(
            question,
            results
        )

        return {
            "decision": "SEARCH",
            "answer": answer,
            "sources": results
        }

    # --------------------------------------
    # DIRECT GEMINI ANSWER
    # --------------------------------------

    answer = generate_answer(question)

    return {
        "decision": "NO_SEARCH",
        "answer": answer,
        "sources": []
    }













# import os
# from dotenv import load_dotenv
# from google import genai
# from ddgs import DDGS


# # ==========================================
# # LOAD API KEY
# # ==========================================

# load_dotenv()

# api_key = os.getenv("GEMINI_API_KEY")

# if not api_key:
#     raise Exception("GEMINI_API_KEY not found in .env")

# client = genai.Client(api_key=api_key)


# # ==========================================
# # DECIDE WHETHER SEARCH IS NEEDED
# # ==========================================

# def should_search(question):

#     question_lower = question.lower().strip()

#     # Current information keywords
#     search_keywords = [
#         "latest",
#         "recent",
#         "today",
#         "this week",
#         "this month",
#         "current",
#         "news",
#         "update",
#         "updates",
#         "new release",
#         "released",
#         "price",
#         "prices",
#         "2026",
#         "yesterday",
#         "tomorrow",
#         "this year"
#     ]

#     for keyword in search_keywords:

#         if keyword in question_lower:
#             return "SEARCH"


#     # General educational questions
#     no_search_patterns = [
#         "what is",
#         "what are",
#         "who is",
#         "who are",
#         "what does",
#         "what do",
#         "explain",
#         "define",
#         "meaning of",
#         "difference between",
#         "how does",
#         "how do",
#         "why is",
#         "why are"
#     ]

#     for pattern in no_search_patterns:

#         if question_lower.startswith(pattern):
#             return "NO_SEARCH"


#     # Ask Gemini for unclear questions
#     prompt = f"""
# You are a search decision system.

# User question:
# {question}

# Decide whether this question requires CURRENT information from the internet.

# Return ONLY:

# SEARCH

# or

# NO_SEARCH

# Use SEARCH when:
# - Current information is required.
# - Latest information is requested.
# - News or updates are requested.
# - Information may have changed recently.

# Use NO_SEARCH for:
# - General knowledge.
# - Educational explanations.
# - Basic programming concepts.
# - Definitions.
# - Concepts that do not require current information.
# """

#     response = client.interactions.create(
#         model="gemini-3.6-flash",
#         input=prompt
#     )

#     decision = response.output_text.strip().upper()

#     if decision == "SEARCH":
#         return "SEARCH"

#     return "NO_SEARCH"


# # ==========================================
# # WEB SEARCH
# # ==========================================

# def search_web(query):

#     results = DDGS().text(
#         query,
#         max_results=5
#     )

#     return list(results)


# # ==========================================
# # REMOVE DUPLICATES
# # ==========================================

# def clean_results(results):

#     unique_results = []
#     seen_urls = set()

#     for result in results:

#         url = result.get("href")

#         if url and url not in seen_urls:

#             seen_urls.add(url)
#             unique_results.append(result)

#     return unique_results


# # ==========================================
# # PREPARE RESEARCH DATA
# # ==========================================

# def prepare_research_data(results):

#     research_data = ""

#     for i, result in enumerate(results, start=1):

#         title = result.get(
#             "title",
#             "No title"
#         )

#         url = result.get(
#             "href",
#             "No URL"
#         )

#         description = result.get(
#             "body",
#             "No description"
#         )

#         research_data += f"""
# SOURCE {i}

# Title: {title}

# URL: {url}

# Description:
# {description}

# --------------------------------
# """

#     return research_data


# # ==========================================
# # GENERATE ANSWER
# # ==========================================

# def generate_answer(question, search_results=None):

#     if search_results:

#         research_data = prepare_research_data(
#             search_results
#         )

#         prompt = f"""
# You are an AI research assistant.

# User question:
# {question}

# Web research results:

# {research_data}

# Answer the user's question using the research results.

# Rules:

# 1. Explain clearly.
# 2. Use simple language.
# 3. Use the provided sources.
# 4. Do not invent facts.
# 5. Do not invent sources.
# 6. If information is insufficient, say so.
# 7. Add [Source 1], [Source 2], etc. after important claims.
# """

#     else:

#         prompt = f"""
# You are a helpful AI assistant.

# User question:
# {question}

# Answer directly.

# Use simple and clear language.
# """

#     response = client.interactions.create(
#         model="gemini-3.6-flash",
#         input=prompt
#     )

#     return response.output_text


# # ==========================================
# # MAIN RESEARCH FUNCTION
# # ==========================================

# def research_question(question):

#     # Step 1
#     decision = should_search(question)

#     # Step 2
#     if decision == "SEARCH":

#         results = search_web(question)

#         results = clean_results(results)

#         # Step 3
#         answer = generate_answer(
#             question,
#             results
#         )

#         return {
#             "decision": decision,
#             "answer": answer,
#             "sources": results
#         }

#     else:

#         answer = generate_answer(question)

#         return {
#             "decision": decision,
#             "answer": answer,
#             "sources": []
#         }