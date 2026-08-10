import os
import re
import sqlite3
import asyncio
from datetime import datetime, timezone

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
MLBB_API_KEY = os.getenv("MLBB_API_KEY", "").strip()
API_URL = os.getenv("MLBB_API_URL", "https://api.jebray.com/tools/check").strip()
UPDATE_HOURS = int(os.getenv("UPDATE_HOURS", "6"))

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing in .env")
if not MLBB_API_KEY:
    raise RuntimeError("MLBB_API_KEY is missing in .env")

DB = "players.db"

RANK_ROLES = [
    "Warrior",
    "Elite",
    "Master",
    "Grandmaster",
    "Epic",
    "Legend",
    "Mythic",
    "Mythical Honor",
    "Mythical Glory",
    "Mythical Immortal",
]

RANK_ALIASES = {
    "warrior": "Warrior",
    "elite": "Elite",
    "master": "Master",
    "grandmaster": "Grandmaster",
    "epic": "Epic",
    "legend": "Legend",
    "mythic": "Mythic",
    "mythical honor": "Mythical Honor",
    "mythic honor": "Mythical Honor",
    "mythical glory": "Mythical Glory",
    "mythic glory": "Mythical Glory",
    "mythical immortal": "Mythical Immortal",
    "mythic immortal": "Mythical Immortal",
}

def db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS players (
            discord_id INTEGER PRIMARY KEY,
            player_id INTEGER NOT NULL,
            zone_id INTEGER,
            nickname TEXT,
            rank TEXT,
            updated_at TEXT
        )
    """)
    conn.commit()
    return conn

def normalize_rank(raw: str | None):
    if not raw:
        return None
    s = re.sub(r"\s+", " ", raw.strip().lower())
    return RANK_ALIASES.get(s)

async def fetch_player(player_id: int, zone_id: int | None):
    payload = {"player_id": player_id}
    if zone_id is not None:
        payload["zone_id"] = zone_id

    headers = {
        "X-API-Key": MLBB_API_KEY,
        "Content-Type": "application/json",
        "User-Agent": "BANKAI-MLBB-Discord-Bot/1.0",
    }

    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(API_URL, json=payload, headers=headers) as resp:
            try:
                data = await resp.json()
            except Exception:
                text = await resp.text()
                raise RuntimeError(f"API returned HTTP {resp.status}: {text[:300]}")

            if resp.status != 200 or not data.get("success"):
                raise RuntimeError(data.get("error", f"API returned HTTP {resp.status}"))

            return data["data"]

async def get_or_create_rank_role(guild: discord.Guild, role_name: str):
    role = discord.utils.get(guild.roles, name=role_name)
    if role:
        return role

    return await guild.create_role(
        name=role_name,
        reason="MLBB automatic rank roles"
    )

async def apply_rank_role(member: discord.Member, rank: str):
    guild = member.guild
    target = await get_or_create_rank_role(guild, rank)

    # Remove other MLBB rank roles.
    old_roles = [
        r for r in member.roles
        if r.name in RANK_ROLES and r != target
    ]
    if old_roles:
        await member.remove_roles(*old_roles, reason="MLBB rank update")

    # Bot can only assign roles below its highest role.
    if target >= guild.me.top_role:
        raise RuntimeError(
            f"Роль **{target.name}** выше или на одном уровне с ролью бота. "
            "Подними роль бота выше MLBB-ролей в Настройки сервера → Роли."
        )

    if target not in member.roles:
        await member.add_roles(target, reason=f"MLBB rank: {rank}")

class MLBBBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        db().close()
        await self.tree.sync()
        self.auto_update.start()

    async def on_ready(self):
        print(f"Logged in as {self.user} ({self.user.id})")

    @tasks.loop(hours=UPDATE_HOURS)
    async def auto_update(self):
        conn = db()
        rows = conn.execute(
            "SELECT discord_id, player_id, zone_id FROM players"
        ).fetchall()
        conn.close()

        for discord_id, player_id, zone_id in rows:
            for guild in self.guilds:
                member = guild.get_member(discord_id)
                if not member:
                    continue
                try:
                    data = await fetch_player(player_id, zone_id)
                    rank = normalize_rank(data.get("rank"))
                    nickname = data.get("nickname", "Unknown")
                    if rank:
                        await apply_rank_role(member, rank)
                        conn = db()
                        conn.execute(
                            "UPDATE players SET nickname=?, rank=?, updated_at=? WHERE discord_id=?",
                            (nickname, rank, datetime.now(timezone.utc).isoformat(), discord_id)
                        )
                        conn.commit()
                        conn.close()
                except Exception as e:
                    print(f"Auto-update failed for {discord_id}: {e}")
                await asyncio.sleep(1)

bot = MLBBBot()

@bot.tree.command(name="setup", description="Создать роли MLBB и проверить настройки бота")
@app_commands.default_permissions(administrator=True)
async def setup(interaction: discord.Interaction):
    guild = interaction.guild
    if guild is None:
        return await interaction.response.send_message("Эта команда работает только на сервере.", ephemeral=True)

    created = []
    for name in RANK_ROLES:
        role = discord.utils.get(guild.roles, name=name)
        if not role:
            await guild.create_role(name=name, reason="MLBB rank roles")
            created.append(name)

    await interaction.response.send_message(
        "Готово. " +
        (f"Создал роли: {', '.join(created)}. " if created else "Роли уже были созданы. ") +
        "Теперь ОБЯЗАТЕЛЬНО подними роль бота выше всех MLBB-ролей: "
        "Настройки сервера → Роли → роль бота → перетащи её выше Warrior/Elite/... .",
        ephemeral=True
    )

@bot.tree.command(name="link", description="Привязать свой MLBB аккаунт и получить роль по рангу")
@app_commands.describe(
    player_id="Твой MLBB ID, например 178200793",
    zone_id="Server/Zone ID, например 6077"
)
async def link(interaction: discord.Interaction, player_id: int, zone_id: int | None = None):
    await interaction.response.defer(ephemeral=True)

    try:
        data = await fetch_player(player_id, zone_id)
        nickname = data.get("nickname", "Unknown")
        raw_rank = data.get("rank")
        rank = normalize_rank(raw_rank)

        if not rank:
            return await interaction.followup.send(
                f"Аккаунт найден (**{nickname}**), но ранг `{raw_rank}` не удалось распознать. "
                "Скинь разработчику пример ответа API для добавления нового варианта.",
                ephemeral=True
            )

        conn = db()
        conn.execute("""
            INSERT INTO players(discord_id, player_id, zone_id, nickname, rank, updated_at)
            VALUES(?,?,?,?,?,?)
            ON CONFLICT(discord_id) DO UPDATE SET
                player_id=excluded.player_id,
                zone_id=excluded.zone_id,
                nickname=excluded.nickname,
                rank=excluded.rank,
                updated_at=excluded.updated_at
        """, (
            interaction.user.id, player_id, zone_id, nickname, rank,
            datetime.now(timezone.utc).isoformat()
        ))
        conn.commit()
        conn.close()

        member = interaction.guild.get_member(interaction.user.id)
        await apply_rank_role(member, rank)

        await interaction.followup.send(
            f"✅ **{nickname}**\n"
            f"MLBB ID: `{player_id}`\n"
            f"Ранг: **{rank}**\n\n"
            f"Роль **{rank}** выдана. Проверка ранга будет повторяться каждые {UPDATE_HOURS} ч.",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"❌ Не получилось: {e}", ephemeral=True)

@bot.tree.command(name="rank", description="Показать привязанный MLBB аккаунт и обновить роль")
async def rank(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    conn = db()
    row = conn.execute(
        "SELECT player_id, zone_id FROM players WHERE discord_id=?",
        (interaction.user.id,)
    ).fetchone()
    conn.close()

    if not row:
        return await interaction.followup.send(
            "Ты ещё не привязал MLBB. Используй `/link`.",
            ephemeral=True
        )

    try:
        data = await fetch_player(row[0], row[1])
        nickname = data.get("nickname", "Unknown")
        rank_raw = data.get("rank")
        rank_name = normalize_rank(rank_raw)

        if rank_name:
            await apply_rank_role(interaction.guild.get_member(interaction.user.id), rank_name)

        await interaction.followup.send(
            f"🎮 **{nickname}**\n"
            f"ID: `{row[0]}`\n"
            f"Ранг: **{rank_raw}**\n"
            f"Роль синхронизирована.",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"❌ Ошибка проверки: {e}", ephemeral=True)

@bot.tree.command(name="unlink", description="Отвязать свой MLBB аккаунт")
async def unlink(interaction: discord.Interaction):
    conn = db()
    conn.execute("DELETE FROM players WHERE discord_id=?", (interaction.user.id,))
    conn.commit()
    conn.close()

    member = interaction.guild.get_member(interaction.user.id)
    roles = [r for r in member.roles if r.name in RANK_ROLES]
    if roles:
        await member.remove_roles(*roles, reason="MLBB account unlinked")

    await interaction.response.send_message("✅ MLBB аккаунт отвязан, ранг-роль снята.", ephemeral=True)

bot.run(DISCORD_TOKEN)
