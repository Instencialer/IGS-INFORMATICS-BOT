import discord
from discord.ext import commands, tasks
import logging
from dotenv import load_dotenv
import os
import requests
import asyncio
import json

load_dotenv()
token = os.getenv('DISCORD_TOKEN')

handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)
CHANNEL_ID = 1447542147073966204

USERS_FILE = "users.json"
LAST_SUBMISSION_FILE = "last_submissions.json"

if os.path.exists(USERS_FILE):
    with open(USERS_FILE, "r") as f:
        CODEFORCES_USERS = json.load(f)  # {discord_user_id: handle}
else:
    CODEFORCES_USERS = {}

if os.path.exists(LAST_SUBMISSION_FILE):
    with open(LAST_SUBMISSION_FILE, "r") as f:
        last_submission_ids = json.load(f)
else:
    last_submission_ids = {}

@bot.event
async def on_ready():
    print(f"We are ready to go, {bot.user.name}")

    for discord_id, handle in CODEFORCES_USERS.items():
        if handle not in last_submission_ids:
            url = f"https://codeforces.com/api/user.status?handle={handle}"
            response = requests.get(url).json()
            if response['status'] == 'OK' and response['result']:
                last_submission_ids[handle] = response['result'][0]['id']
            else:
                last_submission_ids[handle] = None

    check_submissions.start()

@bot.command()
async def register(ctx, handle: str):
    url = f"https://codeforces.com/api/user.info?handles={handle}"
    response = requests.get(url).json()

    if response['status'] != 'OK':
        await ctx.send(f"❌ Handle `{handle}` tidak valid sorry.")
        return

    CODEFORCES_USERS[str(ctx.author.id)] = handle

    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(CODEFORCES_USERS, f, indent=4, ensure_ascii=False)
        await ctx.send(f"✅ Akun `{handle}` sudah diregister!")
    except Exception as e:
        await ctx.send(f"❌ Gagal menyimpan handle: {e}")

@bot.command()
async def unregister(ctx):
    """Unregister your Codeforces handle"""
    user_id = str(ctx.author.id)

    if user_id not in CODEFORCES_USERS:
        await ctx.send("❌akun Codeforces belum terdaftar.")
        return

    # Hapus handle dari dictionary
    handle = CODEFORCES_USERS.pop(user_id)

    # Simpan perubahan ke file
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(CODEFORCES_USERS, f, indent=4, ensure_ascii=False)
        await ctx.send(f"✅ Akun `{handle}` berhasil di-unregister.")
    except Exception as e:
        await ctx.send(f"❌ Gagal menghapus akun: {e}")

    # Optional: hapus juga dari last_submission_ids supaya bot tidak lagi melacaknya
    if handle in last_submission_ids:
        last_submission_ids.pop(handle)
        with open(LAST_SUBMISSION_FILE, "w", encoding="utf-8") as f:
            json.dump(last_submission_ids, f, indent=4)


@bot.command()
async def soal(ctx, rating: int = None, *, tags: str = None):
    url = "https://codeforces.com/api/problemset.problems"
    response = requests.get(url).json()

    if response['status'] != 'OK':
        await ctx.send("❌ System lagi down.")
        return

    problems = response['result']['problems']

    # Filter by rating if provided
    if rating:
        problems = [p for p in problems if 'rating' in p and p['rating'] == rating]

    # Filter by tags using OR logic
    if tags:
        tag_list = [t.strip().lower() for t in tags.split(',')]
        problems = [
            p for p in problems
            if 'tags' in p and any(tag in [x.lower() for x in p['tags']] for tag in tag_list)
        ]

    # Filter only "newish" problems based on contestId
    NEWEST_CONTEST_ID = 1000  # ubah sesuai keinginan
    problems = [p for p in problems if p.get('contestId', 0) >= NEWEST_CONTEST_ID]

    if not problems:
        await ctx.send("❌ Problem tidak ketemu.")
        return

    import random
    problem = random.choice(problems)
    await ctx.send(
        f"Gas coba solve soal baru:\n"
        f"**{problem['name']}**\n"
        f"Link: https://codeforces.com/problemset/problem/{problem['contestId']}/{problem['index']}\n"
        f"Contest ID: {problem.get('contestId')}\n"
        f"Rating: {problem.get('rating', 'N/A')}\n"
        f"Tags: {', '.join(problem.get('tags', []))}"
    )


    
@tasks.loop(seconds=15)
async def check_submissions():
    for discord_id, handle in CODEFORCES_USERS.items():
        url = f"https://codeforces.com/api/user.status?handle={handle}"
        response = requests.get(url).json()
        if response['status'] != 'OK' or not response['result']:
            continue

        latest = response['result'][0]
        last_id = last_submission_ids.get(handle)

        verdict = latest.get('verdict', 'UNKNOWN')
        if verdict == "TESTING":
            continue

        if latest['id'] != last_id:
            last_submission_ids[handle] = latest['id']

            problem = latest['problem']
            verdict = latest.get('verdict', 'UNKNOWN')
            rating = problem.get('rating', 'N/A')
            tags = ', '.join(problem.get('tags', []))

            channel = bot.get_channel(CHANNEL_ID)
            if channel:
                await channel.send(
                    f"**{handle}** submit soal: **{problem['name']}**\n"
                    f"Link: https://codeforces.com/problemset/problem/{problem['contestId']}/{problem['index']}\n"
                    f"Rating: {rating}\n"
                    f"Tags: {tags}\n"
                    f"Verdict: {verdict}"
                )

    # Save last_submission_ids to file so it persists after reboot
    with open(LAST_SUBMISSION_FILE, "w") as f:
        json.dump(last_submission_ids, f, indent=4)

bot.run(token, log_handler=handler, log_level=logging.DEBUG)