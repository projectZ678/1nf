#!/usr/bin/env python3
"""
Simple Discord Public Records Bot
Command: !search <name / company / keyword>

All keys are loaded from environment variables.
"""

import discord
from discord.ext import commands
import requests
import asyncio
import os

# ========== LOAD FROM ENVIRONMENT VARIABLES ==========
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OPENFEC_API_KEY = os.getenv("OPENFEC_API_KEY", "")          # optional
COMPANIES_HOUSE_API_KEY = os.getenv("COMPANIES_HOUSE_API_KEY", "")  # optional
USER_AGENT = os.getenv("USER_AGENT", "PublicRecordsBot contact@example.com")

# =====================================================

if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN environment variable is required")

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)


def safe_get(url, headers=None, params=None, auth=None):
    try:
        r = requests.get(url, headers=headers, params=params, auth=auth, timeout=18)
        if r.status_code == 200:
            return r.json()
        return None
    except:
        return None


async def search_sec_edgar(query: str) -> str:
    url = "https://efts.sec.gov/LATEST/search-index"
    params = {
        "q": f'"{query}"',
        "dateRange": "custom",
        "startdt": "2018-01-01",
        "enddt": "2026-12-31",
        "forms": "10-K,10-Q,8-K,4,D",
        "from": 0,
        "size": 6
    }
    headers = {"User-Agent": USER_AGENT}

    data = safe_get(url, headers=headers, params=params)
    if not data or "hits" not in data:
        return "SEC EDGAR: No results found"

    hits = data.get("hits", {}).get("hits", [])
    total = data.get("hits", {}).get("total", {}).get("value", 0)

    lines = [f"SEC EDGAR — {total} total hits (showing {len(hits)})"]
    for hit in hits:
        s = hit.get("_source", {})
        name = s.get("display_names", ["Unknown"])[0]
        form = s.get("form", "?")
        date = s.get("file_date", "?")
        cik = s.get("ciks", [""])[0]
        lines.append(f"• {name} | {form} | {date} | CIK {cik}")

    return "\n".join(lines)


async def search_usaspending(query: str) -> str:
    url = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
    payload = {
        "filters": {
            "recipient_search_text": [query],
            "time_period": [{"start_date": "2018-01-01", "end_date": "2026-12-31"}]
        },
        "fields": ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency", "Start Date"],
        "limit": 6,
        "page": 1,
        "sort": "Award Amount",
        "order": "desc"
    }

    try:
        r = requests.post(url, json=payload, timeout=20)
        if r.status_code != 200:
            return "USAspending: Error"
        data = r.json()
    except:
        return "USAspending: Error"

    results = data.get("results", [])
    if not results:
        return "USAspending: No results found"

    lines = [f"USAspending — Top {len(results)} awards"]
    for item in results:
        name = item.get("Recipient Name", "?")
        amount = item.get("Award Amount", 0)
        agency = item.get("Awarding Agency", "?")
        award_id = item.get("Award ID", "?")
        lines.append(f"• {name} | ${amount:,.0f} | {agency} | {award_id}")

    return "\n".join(lines)


async def search_openfec(query: str) -> str:
    if not OPENFEC_API_KEY:
        return "OpenFEC: Skipped (no API key)"

    lines = ["OpenFEC"]

    # Candidates
    url = "https://api.open.fec.gov/v1/candidates/search/"
    params = {"q": query, "api_key": OPENFEC_API_KEY, "per_page": 4}
    data = safe_get(url, params=params)

    if data and data.get("results"):
        lines.append("Candidates:")
        for c in data["results"]:
            lines.append(f"• {c.get('name')} ({c.get('party')}) – {c.get('office_full')} {c.get('state')}")
    else:
        lines.append("Candidates: none")

    # Committees
    url = "https://api.open.fec.gov/v1/committees/search/"
    params = {"q": query, "api_key": OPENFEC_API_KEY, "per_page": 4}
    data = safe_get(url, params=params)

    if data and data.get("results"):
        lines.append("Committees:")
        for c in data["results"]:
            lines.append(f"• {c.get('name')} ({c.get('committee_type_full')})")
    else:
        lines.append("Committees: none")

    return "\n".join(lines)


async def search_companies_house(query: str) -> str:
    if not COMPANIES_HOUSE_API_KEY:
        return "Companies House: Skipped (no API key)"

    url = "https://api.company-information.service.gov.uk/search/companies"
    params = {"q": query, "items_per_page": 6}
    auth = (COMPANIES_HOUSE_API_KEY, "")

    data = safe_get(url, params=params, auth=auth)
    if not data or "items" not in data:
        return "Companies House: No results found"

    total = data.get("total_results", 0)
    lines = [f"UK Companies House — {total} total (showing {len(data['items'])})"]

    for item in data["items"]:
        title = item.get("title", "?")
        status = item.get("company_status", "?")
        number = item.get("company_number", "?")
        lines.append(f"• {title} ({status}) | {number}")

    return "\n".join(lines)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("------")


@bot.command(name="search")
async def search(ctx, *, query: str = None):
    """Search public records across multiple free APIs"""
    if not query:
        await ctx.send("Please provide a search query.\nExample: `!search Apple Inc`")
        return

    msg = await ctx.send(f"🔍 Searching public records for **{query}** ...")

    results = []

    results.append(await search_sec_edgar(query))
    await asyncio.sleep(0.4)

    results.append(await search_usaspending(query))
    await asyncio.sleep(0.4)

    results.append(await search_openfec(query))
    await asyncio.sleep(0.3)

    results.append(await search_companies_house(query))

    reply = f"**Public Records results for:** `{query}`\n\n"

    for block in results:
        if len(reply) + len(block) + 20 > 1900:
            await ctx.send(reply)
            reply = ""
        reply += f"```\n{block}\n```\n"

    if reply.strip():
        await ctx.send(reply)

    try:
        await msg.delete()
    except:
        pass


@bot.command(name="helpsearch")
async def help_search(ctx):
    await ctx.send(
        "**Public Records Bot**\n"
        "Usage: `!search <name / company / keyword>`\n\n"
        "Sources:\n"
        "• SEC EDGAR (U.S. company filings)\n"
        "• USAspending (Federal contracts & grants)\n"
        "• OpenFEC (Campaign finance)\n"
        "• UK Companies House\n\n"
        "Example: `!search Tesla`"
    )


bot.run(DISCORD_TOKEN)