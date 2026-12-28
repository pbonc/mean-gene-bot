import os
import re
import json
import random
from datetime import datetime
from twitchio.ext import commands
from twitchio.ext.commands import Cog

# Update the path to store quotes in a data/ folder at the repo root
QUOTES_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "quotes.json"))

# Handles Derpdawg has quoted under; `!quote derp` searches all of them.
DERP_HANDLES = frozenset({
    "derpdawg82", "derpdawg603", "derpdawg813", "derpdawg27point7778",
    "derpdawg279e", "derpdawgtb", "derpdawgtv", "derpdawgtbrays",
    "derpdawgpitpirates", "thederpdawg", "thedeurpdawg", "serderpdawg",
    "therealderpdawg",
})

_HANDLE_RE = re.compile(r"@([A-Za-z0-9_]+)")


def quote_handle(quote):
    """Lowercased handle a quote is attributed to.

    Some imported rows have quote text leaked into the user field, so the last @handle wins.
    """
    raw = str(quote.get("user", "")).strip()
    found = _HANDLE_RE.findall(raw)
    return (found[-1] if found else raw.lstrip("@")).lower()


def resolve_quote_handles(name):
    """Handles to search for `!quote <name>`; exact spelling, case-insensitive."""
    name = name.strip().lstrip("@").lower()
    return DERP_HANDLES if name == "derp" else {name}

class QuoteCommand(Cog):
    def __init__(self, bot):
        self.bot = bot
        self.quotes = {}
        self.load_quotes()
        print("📜 QuoteCommand loaded")

    def load_quotes(self):
        if os.path.exists(QUOTES_FILE):
            with open(QUOTES_FILE, "r", encoding="utf-8") as f:
                self.quotes = json.load(f)
        else:
            self.quotes = {}

    def save_quotes(self):
        os.makedirs(os.path.dirname(QUOTES_FILE), exist_ok=True)
        # Save quotes sorted by key (as int)
        sorted_quotes = {str(k): self.quotes[str(k)] for k in sorted(map(int, self.quotes.keys()))}
        with open(QUOTES_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted_quotes, f, indent=2)

    @commands.command(name="quote")
    async def quote(self, ctx: commands.Context):
        parts = ctx.message.content.strip().split(" ", 2)

        # !quote add <quote> <user>
        if len(parts) > 1 and parts[1].lower() == "add":
            if not ctx.author.is_mod:
                await ctx.send("⛔ Only mods can add quotes.")
                return

            content = ctx.message.content.strip()
            prefix = "!quote add"
            if not content.lower().startswith(prefix):
                await ctx.send("⚠️ Usage: !quote add <quote> <user>")
                return

            raw = content[len(prefix):].strip()
            if not raw or " " not in raw:
                await ctx.send("⚠️ Usage: !quote add <quote> <user>")
                return

            *quote_parts, user = raw.split()
            quote_text = " ".join(quote_parts).strip()
            if not quote_text or not user:
                await ctx.send("⚠️ Both quote and user must be provided.")
                return

            quote_id = str(max(map(int, self.quotes.keys()), default=-1) + 1)
            today = datetime.utcnow().strftime("%m/%d/%Y")

            self.quotes[quote_id] = {
                "text": quote_text,
                "user": user,
                "context": "Unknown",
                "date": today
            }

            self.save_quotes()
            await ctx.send(f"✅ Quote #{quote_id} added!")
            return

        # !quote X (display quote #X)
        if len(parts) > 1 and parts[1].isdigit():
            quote_id = parts[1]
            quote = self.quotes.get(quote_id)
            if not quote:
                await ctx.send(f"❌ Quote #{quote_id} not found.")
                return
        elif len(parts) > 1 and parts[1].strip():
            # !quote @user (random quote from that exact handle)
            handles = resolve_quote_handles(parts[1])
            matches = {
                qid: q for qid, q in self.quotes.items()
                if q.get("text") != "MISSING QUOTE" and quote_handle(q) in handles
            }
            if not matches:
                await ctx.send("User not found")
                return
            quote_id = random.choice(list(matches.keys()))
            quote = matches[quote_id]
        else:
            # !quote (random existing quote)
            if not self.quotes:
                await ctx.send("📭 No quotes available.")
                return
            # Only select quotes that are not missing
            valid_quotes = {qid: q for qid, q in self.quotes.items() if q["text"] != "MISSING QUOTE"}
            if not valid_quotes:
                await ctx.send("📭 No valid quotes available.")
                return
            quote_id = random.choice(list(valid_quotes.keys()))
            quote = valid_quotes[quote_id]

        try:
            dt = datetime.strptime(quote["date"], "%m/%d/%Y")
            formatted_date = dt.strftime("%B %d, %Y")
        except Exception:
            formatted_date = quote["date"]

        await ctx.send(
            f'Quote #{quote_id}: "{quote["text"]}" — {quote["user"]} ({formatted_date})'
        )

    @commands.command(name="myquotes")
    async def myquotes(self, ctx: commands.Context):
        user = ctx.author.name.lower()
        # Quotes are attributed by "user" field, case-insensitive, ignore leading @ if present
        user_quotes = {
            qid: q for qid, q in self.quotes.items()
            if q.get("user", "").lstrip("@").lower() == user
        }

        total = len(user_quotes)
        if total == 0:
            await ctx.send(f"📭 No quotes found for {ctx.author.name}.")
            return

        # If 15 or fewer, show all; else, show a random sample of 15 IDs
        sample_count = min(15, total)
        if total <= 15:
            sample_ids = sorted(user_quotes.keys(), key=lambda x: int(x))
        else:
            sample_ids = random.sample(list(user_quotes.keys()), sample_count)
            sample_ids = sorted(sample_ids, key=lambda x: int(x))

        formatted_ids = ", ".join(sample_ids)
        await ctx.send(f'📘 {ctx.author.name}, you have {total} quotes, including: {formatted_ids}')

def prepare(bot: commands.Bot):
    print("🧠 Preparing QuoteCommand cog...")
    if bot.get_cog("QuoteCommand"):
        print("⚠️ QuoteCommand already loaded, skipping.")
        return
    bot.add_cog(QuoteCommand(bot))