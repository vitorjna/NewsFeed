#!/usr/bin/env python3
"""
Standalone LLM News Analyzer Utility

Supports:
1. Analyze scores (relevance, importance, urgency)
2. Summarize (short and long summaries)
3. Generate hashtags

Can be used in three ways:
1. Direct edit: Paste your text into `INPUT_TEXT` below and run `python utils/analyze_llm.py`
2. Interactive CLI: Run `python utils/analyze_llm.py` without arguments and follow prompts
3. Command-line flags: `python utils/analyze_llm.py --mode summarize --text "..."`
"""

import sys
import os
import json
import time
import re
import datetime
import argparse
from typing import Optional, Dict, Any
from openai import OpenAI

# Ensure UTF-8 output on Windows console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

# ==============================================================================
# CONFIGURATION & PARAMETERS (Hardcoded from NewsFeed app config)
# ==============================================================================
MODEL_GEMMA_4_12B = "Gemma-4-12B-it-MTP-GGUF"
MODEL_GEMMA_4_26B_4A = "Gemma-4-26B-A4B-it-qat"

PRIMARY_API_KEY = "-"
PRIMARY_BASE_URL = "http://192.168.1.224:13305/api/v1/"
PRIMARY_MODEL = MODEL_GEMMA_4_12B
PRIMARY_TIMEOUT = 90

PRIMARY_BACKUP_API_KEY = "-"
PRIMARY_BACKUP_BASE_URL = "http://192.168.1.224:13305/api/v1/"
PRIMARY_BACKUP_MODEL = MODEL_GEMMA_4_12B
PRIMARY_BACKUP_TIMEOUT = 120

SECONDARY_API_KEY = "-"
SECONDARY_BASE_URL = "http://192.168.1.224:13305/api/v1/"
SECONDARY_MODEL = MODEL_GEMMA_4_12B
SECONDARY_TIMEOUT = 120

SECONDARY_BACKUP_API_KEY = "-"
SECONDARY_BACKUP_BASE_URL = "http://192.168.1.224:13305/api/v1/"
SECONDARY_BACKUP_MODEL = MODEL_GEMMA_4_12B
SECONDARY_BACKUP_TIMEOUT = 120

DEFAULT_PROMPT_FOCUS = (
    "breaking news, major world events, high urgency. "
    "FOCUS on events with impact on people's daily lives or significant geopolitical shifts."
)
DEFAULT_LANGUAGE = None
MAX_RETRIES = 2

# ==============================================================================
# MANUAL INPUT (Optional: edit directly here and run `python utils/analyze_llm.py`)
# If INPUT_TEXT is filled and no CLI arguments are supplied, these values are used.
# ==============================================================================
INPUT_TASK = "summarize"  # "scores", "summarize", or "hashtags"
INPUT_TITLE = "Germany and China: Big challenges, new opportunities"
INPUT_TEXT = """February 23, 2026
There is no shortage of gloomy assessments of the global situation at the moment. "In the era of great powers, our freedom is no longer a given. It is under threat," said German Chancellor Friedrich Merz at the opening of the Munich Security Conference. And he explicitly mentioned China: "China has the ambition to shape global affairs, laying the foundations for this over many years with strategic patience. In the foreseeable future, Beijing could draw level with the US in terms of military might. China is systematically exploiting the dependencies of others, reinterpreting the international order on its own terms," Merz said.
The Chancellor no longer sees the US as a reliable partner. In Munich, Chinese Foreign Minister Wang Yi offered the very things that the German government now feels are lacking in Donald Trump's America: multilateralism, a rules-based world order and free trade. In this, Merz seems to see an opportunity.
Shortly before the start of his trip, Merz announced that he would be discussing "strategic partnerships" in Beijing. But how promising is China's offer?
"Not everything China wants is automatically in Germany's interests. That will have to be discussed and negotiated,” Eberhard Sandschneider, a China expert at the Free University of Berlin, told DW.
The old business model no longer works
A large business delegation is travelling with Merz China is Germany's most important trading partner, with a volume of over €250 billion ($294 billion) in 2025. Last year, China surpassed the US once again, which had briefly taken the lead. But trade with China has changed significantly. Germany's trade deficit reached a record high in 2025, amounting to around €90 billion according to estimates by the German Economic Institute. This represents an increase of €30 billion over the previous year alone.
In a recent government statement to the Bundestag, Merz spoke of a "growth gap" with China and emphasized that Germany must become more competitive. Until a few years ago, for example, the German automotive industry was very successful in serving the Chinese market. However, since the transition to electric cars in both countries, the old business model is no longer viable: most large German electric cars are too expensive in China, while China exports incomparably cheaper vehicles to Europe.
"We have been resting on our laurels for too long," says Sandschneider. "We Germans are proud that we build cars and not mobile phones on wheels, as an automotive manager once said. But that is exactly what the Chinese are building, and that is exactly what makes them successful." China has now become "a technological leader," he added. "Keeping up with that will not be easy."
Rare earths leave Germany heavily dependent
The previous federal government under Chancellor Olaf Scholz had already decided to reduce dependence on China. China has a near-global monopoly on some raw materials, especially rare earths, which are needed for electric cars, for example. China's export restrictions on rare earths even led to temporary production stoppages at German car manufacturers in 2025. In addition, experts see security risks posed by Chinese access to data, for example, via communication networks.
The US government has also warned against such dependencies. In Munich, Secretary of State Marco Rubio called on European allies to rally behind the US. Eberhard Sandschneider sees dangers in the development of a bipolar world in which Washington could demand that Germany choose between the US and China. "That puts other countries, not just Germany, in a difficult bind."
Merz's first visit is long overdue
During his visit to China, Friedrich Merz plans to call on President Xi Jinping to stop supporting Russia's war in Ukraine. Eberhard Sandschneider believes this is futile: "Anyone who has failed to understand that China's geostrategic interest consists in not losing Russia would do well to sit down and think things through. The German chancellor, whose visit to China is anyway long overdue, will not succeed in this."
The fact is that Merz's inaugural visit is late in the game, in two senses: late after taking office in May 2025, having previously visited a whole series of other countries, including India. But also late because other Western heads of state and government have already been to China in recent months: French President Emmanuel Macron, British Prime Minister Keir Starmer and Canadian Prime Minister Mark Carney, for example. They all had the same goal that Merz is now pursuing: to gain new economic policy leeway with China's help, which the US had previously restricted.
Merz actually wanted to come in October. But there were diplomatic tensions: Foreign Minister Johann Wadephul had accused China of aggression in the Pacific region and then canceled his visit on short notice when it became clear that no important dialogue partners would be made available to him other than his counterpart Wang Yi. The cancellation was very poorly received in Beijing.
But Merz has not minced his words either: "Suddenly we see China aggressively expanding bases in the South China Sea, encircling Taiwan and openly declaring that it would be prepared, if necessary, to use military force to bring about the so-called reunification of China," he said recently, referring to Taiwan, which Beijing considers a renegade province. This came just a few days before his departure for China. It will be interesting to see whether his criticism will cast a shadow over the visit.
This article was originally written in German.
While you're here: Every Tuesday, DW editors round up what is happening in German politics and society. You can sign up here for the weekly email newsletter, Berlin Briefing.
"""
INPUT_FOCUS = DEFAULT_PROMPT_FOCUS
INPUT_LANGUAGE = DEFAULT_LANGUAGE

# ==============================================================================
# HELPER PARSERS
# ==============================================================================
_MULTI_LINE_JSON_PATTERN = re.compile(r'("[^"]*")\s*\n\s*("[^"]*")(?!\s*:)')
_RETRY_DELAY_PATTERN_1 = re.compile(r'retry in ([\d\.]+)s', re.IGNORECASE)
_RETRY_DELAY_PATTERN_2 = re.compile(r"['\"]retryDelay['\"]\s*:\s*['\"]([\d\.]+)s['\"]")

def extract_json(content: str) -> str:
    """Extracts and cleans JSON object from LLM response."""
    start = content.find('{')
    end = content.rfind('}')
    if start == -1 or end == -1:
        return content

    json_str = content[start:end+1]
    previous_str = None
    while previous_str != json_str:
        previous_str = json_str
        json_str = _MULTI_LINE_JSON_PATTERN.sub(lambda m: f'{m.group(1)[:-1]}\\n\\n{m.group(2)[1:]}', json_str)

    return json_str

def extract_retry_delay(error_message: Any) -> float:
    """Extracts retry delay in seconds from rate limit errors."""
    error_str = str(error_message)
    match = _RETRY_DELAY_PATTERN_1.search(error_str)
    if match:
        return float(match.group(1))
    match = _RETRY_DELAY_PATTERN_2.search(error_str)
    if match:
        return float(match.group(1))
    return 0.0

def clean_hashtags(raw_text: str) -> str:
    """Cleans and formats hashtags to match standard output."""
    hashtags = raw_text.strip()
    if not hashtags:
        return ""

    if '#' in hashtags:
        parts = hashtags.split('#')
        cleaned_parts = []
        if parts[0].strip():
            cleaned_parts.extend(parts[0].split())
        for part in parts[1:]:
            cleaned = "".join(part.split())
            if cleaned:
                cleaned_parts.append(cleaned)
        return " ".join([f"#{p}" for p in cleaned_parts])
    else:
        words = hashtags.split()
        return " ".join([f"#{w.lstrip('#')}" for w in words])

# ==============================================================================
# LLM CLIENT INITIALIZATION & CALL WITH FALLBACK
# ==============================================================================
primary_client = OpenAI(
    api_key=PRIMARY_API_KEY,
    base_url=PRIMARY_BASE_URL,
    timeout=PRIMARY_TIMEOUT
)

primary_backup_client = OpenAI(
    api_key=PRIMARY_BACKUP_API_KEY,
    base_url=PRIMARY_BACKUP_BASE_URL,
    timeout=PRIMARY_BACKUP_TIMEOUT
) if PRIMARY_BACKUP_MODEL else None

secondary_client = OpenAI(
    api_key=SECONDARY_API_KEY,
    base_url=SECONDARY_BASE_URL,
    timeout=SECONDARY_TIMEOUT
)

secondary_backup_client = OpenAI(
    api_key=SECONDARY_BACKUP_API_KEY,
    base_url=SECONDARY_BACKUP_BASE_URL,
    timeout=SECONDARY_BACKUP_TIMEOUT
) if SECONDARY_BACKUP_MODEL else None

def call_llm_with_fallback(
    system_prompt: str,
    user_content: str,
    client: OpenAI,
    model: str,
    backup_client: Optional[OpenAI] = None,
    backup_model: Optional[str] = None,
    tag: str = "LLM",
    article_title: str = ""
) -> Optional[str]:
    """Calls LLM with retry, Google thinking config, and fallback model support."""
    def do_call(cur_client: OpenAI, cur_model: str) -> Optional[str]:
        if "google" in str(cur_client.base_url).lower():
            llm_message = [
                {"role": "user", "content": f"{system_prompt}\n\nUSER REQUEST:\n{user_content}"}
            ]
        else:
            llm_message = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ]

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = cur_client.chat.completions.create(
                    model=cur_model,
                    messages=llm_message,
                    extra_body={
                        'extra_body': {
                            "google": {
                                "thinking_config": {
                                    "thinking_level": "minimal",
                                    "include_thoughts": False
                                }
                            }
                        }
                    }
                )

                response_content = response.choices[0].message.content
                if not response_content:
                    print(f"[{tag}] Warning: Empty response from LLM for '{article_title}' - attempt {attempt}")
                    continue
                return response_content
            except Exception as exc:
                print(f"[{tag}] Error with model {cur_model} for '{article_title}' (attempt {attempt}): {exc}")
                if "quota" in str(exc).lower():
                    print(f"[{tag}] Quota error detected. Skipping retries for this model.")
                    break
                if attempt < MAX_RETRIES:
                    delay = extract_retry_delay(exc)
                    wait_time = min(delay + 1 if delay > 0 else 5, 60)
                    print(f"[{tag}] Retrying in {wait_time}s...")
                    time.sleep(wait_time)
        return None

    result = do_call(client, model)
    if result is None and backup_client:
        print(f"[{tag}] Main model failed for '{article_title}'. Trying backup model: {backup_model}")
        result = do_call(backup_client, backup_model)

    return result

# ==============================================================================
# ANALYZER TASKS
# ==============================================================================
def analyze_scores(
    article_title: str,
    article_content: str,
    prompt_focus: str = DEFAULT_PROMPT_FOCUS
) -> Dict[str, Any]:
    """Analyzes an article for relevance, importance, and urgency scores (1-10)."""
    if not article_title and not article_content:
        return {
            "relevance_score": 0,
            "importance_score": 0,
            "urgency_score": 0,
            "reasoning": "Scoring: No content provided"
        }

    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    system_prompt = f"""
    You are a professional news editor and analyst.
    Your goal is to analyze news articles for a specific Telegram channel.

    Channel Focus: {prompt_focus}
    Current Date: {today_str}

    Output must be strict JSON format with the following keys:
    - reasoning: string (Brief analysis of why this fits or doesn't fit the channel focus)
    - relevance_score: int (1-10) - How well does this align with the specific channel focus? (1=Irrelevant/Noise, 10=Perfect On-Topic Match)
    - importance_score: int (1-10) - How significant is this event globally or within its domain? (1=Trivia, 10=Historic/Major Impact)
    - urgency_score: int (1-10) - Does this require immediate attention? (1=Old/Evergreen, 10=Breaking/Immediate Action)

    Scoring Rules:
    - If relevance is below 6, the article will likely be discarded. Be critical.
    - Urgency should consider the Current Date vs the event date.
    - Importance reflects the magnitude of the event, not just user interest.

    IMPORTANT: Response must be ONLY the JSON object. Do not include any explanations, greetings, or markdown markers outside the JSON.
    """

    user_content = f"Title: {article_title}\nContent/Summary: {article_content}"

    response_content = call_llm_with_fallback(
        system_prompt=system_prompt,
        user_content=user_content,
        client=primary_client,
        model=PRIMARY_MODEL,
        backup_client=primary_backup_client,
        backup_model=PRIMARY_BACKUP_MODEL,
        tag="Score Analyzer",
        article_title=article_title
    )

    if response_content:
        try:
            content = extract_json(response_content)
            data = json.loads(content, strict=False)
            return {
                "relevance_score": int(data.get('relevance_score', 0)),
                "importance_score": int(data.get('importance_score', 0)),
                "urgency_score": int(data.get('urgency_score', 0)),
                "reasoning": data.get('reasoning', 'No reasoning provided')
            }
        except Exception as e:
            print(f"[Score Analyzer] Error parsing JSON from model output: {e}")

    return {
        "relevance_score": 0,
        "importance_score": 0,
        "urgency_score": 0,
        "reasoning": "Analysis failed"
    }

def generate_summaries(
    article_title: str,
    article_content: str,
    language: Optional[str] = DEFAULT_LANGUAGE
) -> Dict[str, Any]:
    """Generates short and long summaries for an article."""
    lang_instruction = (
        f"The summaries MUST be written in {language}."
        if language else
        "The summaries MUST be written in the same language as the news article provided."
    )

    system_prompt = f"""
    You are a professional news editor.
    Your goal is to summarize news articles for a Telegram channel.

    CRITICAL: {lang_instruction}

    First, analyze if the content is a valid individual news article.
    REJECT if:
    - It is a newsletter, a "digest" summarizing multiple different unrelated stories, or a podcast announcement post.
    - It is a generic landing page, login page, or error page.
    - It is a promotional or marketing piece masquerading as news.
    - There is not enough content to summarize.

    Output must be strict JSON format with the following keys:
    - is_valid_news: boolean (true if valid news article, false if rejected based on criteria above)
    - rejection_reason: string (if is_valid_news is false, explain why concisely. Otherwise null or empty string)
    - short_summary: string (1-2 sentences, engaging but factual. Suitable for a notification. No emojis)
    - long_summary: string (2-3 short paragraphs, max 2-3 sentences each. Each paragraph MUST start with an appropriate emoji. Focus on the "Who, What, Where, Why" for the content. Do not use headings, only the emoji. Leave an empty line between paragraphs.)

    Source Accuracy (CRITICAL):
    - Use ONLY the names, formal titles, and roles that appear verbatim in the article text.
    - If the article mentions only a formal title, do NOT guess or fill in a name. Use the formal title as written in the article.
    - If the article mentions only a name, do NOT add formal titles like "President", "Chancellor", etc.
    - NEVER add qualifiers like "former", "ex-", "current" to any title unless the article itself uses that exact word.
    - Ensure all key entities are preserved accurately as they appear in the text.
    - Do not hallucinate facts, formal titles, names, events, or anything not present in the source text.
    - NEVER use meta-phrases like "the article mentions", "the publisher reports", "the newspaper asks", or refer to the text, author, or reporting itself. Report the facts directly as an independent observer.
    - NEVER mention emailing or contacting anyone, or the name of the publisher.

    Formatting:
    - DO NOT USE MARKDOWN (no **, __, [], etc.).
    - Use HTML tags ONLY for specific emphasis: <b>bold</b>, <i>italic</i>.
    - Escape any quotes in the text to ensure the JSON is valid.

    IMPORTANT: Response must be ONLY the JSON object. Do not include any text outside the JSON.
    """

    user_content = f"Title: {article_title}\nContent/Summary: {article_content}"

    response_content = call_llm_with_fallback(
        system_prompt=system_prompt,
        user_content=user_content,
        client=primary_client,
        model=PRIMARY_MODEL,
        backup_client=primary_backup_client,
        backup_model=PRIMARY_BACKUP_MODEL,
        tag="Summary Generator",
        article_title=article_title
    )

    if response_content:
        try:
            content = extract_json(response_content)
            data = json.loads(content, strict=False)
            return {
                "short_summary": data.get('short_summary', ''),
                "long_summary": data.get('long_summary', ''),
                "is_valid_news": bool(data.get('is_valid_news', True)),
                "rejection_reason": data.get('rejection_reason', '')
            }
        except Exception as e:
            print(f"[Summary Generator] Error parsing JSON from model output: {e}")

    return {
        "short_summary": "",
        "long_summary": "",
        "is_valid_news": False,
        "rejection_reason": "Analysis failed"
    }

def generate_hashtags(
    article_title: str,
    article_content: str,
    language: Optional[str] = DEFAULT_LANGUAGE
) -> str:
    """Generates 2 to 3 discoverable hashtags for an article using secondary LLM."""
    lang_instruction = (
        f"The hashtags MUST be written in {language}."
        if language else
        "The hashtags MUST be written in the same language as the news article provided."
    )

    system_prompt = f"""
    You are a social media expert specializing in Telegram.
    Your goal is to generate 2 to 3 highly relevant, discoverable hashtags for a news article.

    CRITICAL: {lang_instruction}

    Hashtag Selection Priority (pick in this order until you have 2-3):
    1. Key Entity: The most prominent person, company, or organization in the story (e.g., #NASA, #Tesla, #EU).
    2. Core Topic: The broad subject area (e.g., #AI, #ClimateChange, #Elections).
    3. Geography: Only if the location is central to the story (e.g., #Ukraine, #California).

    Formatting Rules:
    - Use CamelCase for multi-word hashtags (e.g., #ClimateChange, NOT #climatechange or #climate_change).
    - Each hashtag must be a single word or CamelCase compound with NO spaces, punctuation, hyphens, or special characters.
    - Keep each hashtag short: maximum 20 characters.

    AVOID these generic, low-value hashtags:
    - #News, #BreakingNews, #Update, #Latest, #Breaking, #Alert, #Trending, #World, #Today
    - Hashtags that merely describe the format (e.g., #Article, #Report, #Story)
    - Overly specific or conversational hashtags that nobody would search for

    Output format:
    - Output ONLY the hashtags, separated by a single space.
    - Do NOT include any other text, explanations, numbering, or markdown.
    """

    user_content = f"Title: {article_title}\nContent/Summary: {article_content[:2000]}"

    response_content = call_llm_with_fallback(
        system_prompt=system_prompt,
        user_content=user_content,
        client=secondary_client,
        model=SECONDARY_MODEL,
        backup_client=secondary_backup_client,
        backup_model=SECONDARY_BACKUP_MODEL,
        tag="Hashtag Generator",
        article_title=article_title
    )

    if response_content:
        return clean_hashtags(response_content)

    return ""

# ==============================================================================
# SELF CHECK
# ==============================================================================
def run_self_check():
    """Runs assert-based self checks to verify parsing and helpers."""
    print("Running self checks...")

    # 1. extract_json tests
    raw_json = '{"relevance_score": 8, "importance_score": 7}'
    assert json.loads(extract_json(raw_json)) == {"relevance_score": 8, "importance_score": 7}

    md_wrapped = '```json\n{"short_summary": "Test"}\n```'
    assert json.loads(extract_json(md_wrapped)) == {"short_summary": "Test"}

    split_quoted = '{"long_summary": "Para 1."\n"Para 2."}'
    fixed = extract_json(split_quoted)
    assert "\\n\\n" in fixed

    # 2. extract_retry_delay tests
    err1 = "Rate limit reached. Please retry in 32.5s."
    assert extract_retry_delay(err1) == 32.5
    err2 = 'Resource exhausted: {"retryDelay": "15s"}'
    assert extract_retry_delay(err2) == 15.0

    # 3. clean_hashtags tests
    assert clean_hashtags("#AI #Tech") == "#AI #Tech"
    assert clean_hashtags("#Artificial Intelligence #OpenAI") == "#ArtificialIntelligence #OpenAI"
    assert clean_hashtags("AI Technology") == "#AI #Technology"

    # 4. Clients initialized
    assert primary_client is not None
    assert secondary_client is not None

    print("All self checks passed successfully!")

# ==============================================================================
# CLI / INTERACTIVE RUNNER
# ==============================================================================
def execute_task(task: str, title: str, text: str, focus: str, language: Optional[str]):
    """Executes the chosen task and prints formatted results."""
    task = task.lower().strip()

    print("\n" + "="*50)
    print(f"Executing: {task.upper()}")
    if title:
        print(f"Title: {title}")
    print("="*50 + "\n")

    if task in ("scores", "score", "1"):
        result = analyze_scores(title, text, prompt_focus=focus)
        print("\n--- Analysis Result: Scores ---")
        print(f"Relevance Score : {result['relevance_score']} / 10")
        print(f"Importance Score: {result['importance_score']} / 10")
        print(f"Urgency Score   : {result['urgency_score']} / 10")
        print(f"Reasoning       : {result['reasoning']}")
        print("\nRaw Output:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif task in ("summarize", "summary", "2"):
        result = generate_summaries(title, text, language=language)
        print("\n--- Analysis Result: Summaries ---")
        print(f"Is Valid News   : {result['is_valid_news']}")
        if not result['is_valid_news']:
            print(f"Rejection Reason: {result['rejection_reason']}")
        print(f"\nShort Summary:\n{result['short_summary']}")
        print(f"\nLong Summary:\n{result['long_summary']}")
        print("\nRaw Output:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif task in ("hashtags", "hashtag", "3"):
        result = generate_hashtags(title, text, language=language)
        print("\n--- Analysis Result: Hashtags ---")
        print(f"Hashtags: {result}")

    else:
        print(f"Unknown task '{task}'. Expected 'scores', 'summarize', or 'hashtags'.")

def prompt_multiline(prompt_msg: str) -> str:
    """Reads multiline text until an empty line is entered or EOF."""
    print(prompt_msg)
    lines = []
    try:
        while True:
            line = input()
            if not line and lines:
                break
            lines.append(line)
    except EOFError:
        pass
    return "\n".join(lines).strip()

def run_interactive():
    """Interactive console prompt mode."""
    print("="*50)
    print("        Standalone News Analyzer LLM Util        ")
    print("="*50)
    print("Choose action:")
    print("  [1] Analyze scores (relevance, importance, urgency)")
    print("  [2] Summarize (short & long summary)")
    print("  [3] Generate hashtags")

    choice = input("\nEnter choice (1/2/3) [default: 1]: ").strip() or "1"
    task_map = {"1": "scores", "2": "summarize", "3": "hashtags"}
    task = task_map.get(choice, choice)

    title = input("\nArticle Title (optional, press Enter to skip): ").strip()
    text = prompt_multiline("\nEnter/paste article content (press Enter on empty line or EOF to finish): ")

    if not text and not title:
        print("Error: No title or text provided. Exiting.")
        return

    focus = DEFAULT_PROMPT_FOCUS
    language = DEFAULT_LANGUAGE

    if task == "scores":
        custom_focus = input(f"\nChannel focus [default: '{DEFAULT_PROMPT_FOCUS[:45]}...']: ").strip()
        if custom_focus:
            focus = custom_focus
    else:
        custom_lang = input("\nTarget language [default: Same as article]: ").strip()
        if custom_lang:
            language = custom_lang

    execute_task(task, title, text, focus, language)

def main():
    parser = argparse.ArgumentParser(description="Standalone LLM News Analyzer Utility")
    parser.add_argument("-m", "--mode", choices=["scores", "summarize", "hashtags"], help="Task to execute")
    parser.add_argument("-t", "--title", default="", help="Article title")
    parser.add_argument("--text", default="", help="Article text content")
    parser.add_argument("-f", "--file", default="", help="Path to text file containing article content")
    parser.add_argument("--focus", default=DEFAULT_PROMPT_FOCUS, help="Channel focus for scoring")
    parser.add_argument("-l", "--language", default=DEFAULT_LANGUAGE, help="Target language for summaries/hashtags")
    parser.add_argument("-i", "--interactive", action="store_true", help="Launch interactive prompt")
    parser.add_argument("--self-check", action="store_true", help="Run internal self checks")

    args = parser.parse_args()

    if args.self_check:
        run_self_check()
        return

    # If --interactive explicitly requested
    if args.interactive:
        run_interactive()
        return

    # If CLI arguments specified
    if args.mode:
        text = args.text
        if args.file and os.path.exists(args.file):
            with open(args.file, "r", encoding="utf-8") as fp:
                text = fp.read()
        elif not text and not sys.stdin.isatty():
            text = sys.stdin.read().strip()

        execute_task(args.mode, args.title, text, args.focus, args.language)
        return

    # If text was placed in INPUT_TEXT at the top of the file
    if INPUT_TEXT.strip():
        execute_task(INPUT_TASK, INPUT_TITLE, INPUT_TEXT.strip(), INPUT_FOCUS, INPUT_LANGUAGE)
        return

    # Default to interactive mode if no arguments and no hardcoded input text
    run_interactive()

if __name__ == "__main__":
    main()
