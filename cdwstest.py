import discord
from discord.ext import commands
import json
import os
import uuid
from datetime import datetime, timedelta
import requests
import pytz

# ---------- 全域變數 ----------
temp_bans = {}      # 記錄 timeban 嘅解鎖時間
kicked_users = {}   # 記錄被踢後禁止加入嘅用戶及解鎖時間


# ---------- Bot 設定 ----------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='/', intents=intents)

# 多個允許使用嘅角色 ID
TESTER_ROLE_IDS = [
    1485172293335257098,
    1485172527440334940,
    1485172246996713634,
    1485173287695683616,
    1485173769038336070,
    1485172158815801455, 
    1485172078683361330 
]

async def global_tester_check(interaction: discord.Interaction):
    for role_id in TESTER_ROLE_IDS:
        role = interaction.guild.get_role(role_id)
        if role and role in interaction.user.roles:
            return True
    await interaction.response.send_message('❌ 你冇權限使用此 Bot。', ephemeral=True)
    return False

bot.tree.interaction_check = global_tester_check

# ---------- 事件 ----------
@bot.event
async def on_ready():
    print(f'✅ Bot 已登入 Bot logged in：{bot.user}')
    await bot.tree.sync()
    print('✅ Slash commands synced')

verified_users = set()

import requests

@bot.event
async def on_member_join(member):
    if member.id in kicked_users:
        if datetime.now() < kicked_users[member.id]:
            await member.send(f"⏰ 你因被踢出，需等待至 {kicked_users[member.id].strftime('%H:%M')} 才可重新加入。 You have been kicked out and will need to wait until {kicked_users[member.id].strftime('%H:%M')} before you can rejoin.")
            await member.kick(reason="被踢後 15 分鐘內嘗試重新加入 Tried to rejoin within 15 minutes of being kicked.")
        else:
            del kicked_users[member.id]

# ---------- 管理 ----------
## ---------- Part 1 ----------
WARNINGS_FILE = "warnings.json"

def load_warnings():
    if not os.path.exists(WARNINGS_FILE):
        return {}
    with open(WARNINGS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_warnings(data):
    with open(WARNINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def add_warning(user_id: int, warner_id: int, reason: str):
    data = load_warnings()
    user_id_str = str(user_id)
    
    if user_id_str not in data:
        data[user_id_str] = {"warnings": []}
    
    warning_id = str(uuid.uuid4())
    now = datetime.now()
    expires_at = now + timedelta(days=7)
    
    warning = {
        "id": warning_id,
        "warner_id": warner_id,
        "reason": reason,
        "timestamp": now.isoformat(),
        "expires_at": expires_at.isoformat()
    }
    
    data[user_id_str]["warnings"].append(warning)
    save_warnings(data)
    return warning_id

def get_active_warnings(user_id: int):
    data = load_warnings()
    user_id_str = str(user_id)
    if user_id_str not in data:
        return []
    
    now = datetime.now()
    active = []
    for w in data[user_id_str]["warnings"]:
        expires_at = datetime.fromisoformat(w["expires_at"])
        if expires_at > now:
            active.append(w)
    return active

## ---------- Part 2 ----------
async def send_dm(user: discord.User, action: str, time_limit: str, reason: str):
    message = (
        f"你已被 **{action}**。\n"
        f"⏰ 時限：{time_limit}\n"
        f"📝 原因：{reason}\n\n"
        f"You have been **{action}**.\n"
        f"⏰ Duration: {time_limit}\n"
        f"📝 Reason: {reason}"
    )
    try:
        await user.send(message)
    except:
        pass


# ---------- Cloudflare Workers AI 設定 ----------
# 你喺 Cloudflare Dashboard → REST API → Create Token 拎到嘅 Token
CF_API_KEY = "CLOUDFLARE_API_KEY"
# 你嘅 Account ID（喺 Dashboard 右上角）
CF_ACCOUNT_ID = "CLOUDFLARE_ACCOUNT_ID"
CF_AI_URL = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/meta/llama-3-8b-instruct"

# ---------- /ask 指令 ----------
@bot.tree.command(name='ask', description='問 AI 問題 Ask AI question (Cloudflare)')
async def ask(interaction: discord.Interaction, 問題: str):
await interaction.followup.send(reply[:1900])
    
    headers = {
        "Authorization": f"Bearer {CF_API_KEY}",
        "Content-Type": "application/json"
    }
    data = {
        "messages": [
            {"role": "user", "content": 問題 Question}
        ]
    }
    
    try:
        response = requests.post(CF_AI_URL, headers=headers, json=data, timeout=15)
        result = response.json()
        
        # 檢查有冇錯誤
        if 'result' not in result:
            error_msg = result.get('errors', [{}])[0].get('message', '未知錯誤')
            await interaction.followup.send(f'❌ Cloudflare AI 錯誤 Cloudfare AI error：{error_msg}', ephemeral=True)
            return
        
        reply = result["result"]["response"]
        await interaction.followup.send(reply[:1900], ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f'❌ AI 暫時冇反應 AI has no repsond：{e}', ephemeral=True)

# ---------- /verify 指令 ----------
@bot.tree.command(name='verify', description='驗證身份，成為成員 Verify, become a member')
async def verify(interaction: discord.Interaction):
    user = interaction.user
    role_name = '🐣 新成員 New Member'  

    role = discord.utils.get(interaction.guild.roles, name=role_name)

    if role is None:
        await interaction.response.send_message('❌ 搵唔到「🐣 新成員 New Member 」角色，請通知管理員。 Cannot find "🐣 新成員 New Member" role, please notify admins.', ephemeral=True)
        return

    if role in user.roles:
        await interaction.response.send_message('✅ 你已經係成員啦！You are already a member!', ephemeral=True)
        return

    await user.add_roles(role)
    verified_users.add(user.id)
    await interaction.response.send_message('🎉 驗證成功！你而家係貓狗工作室嘅新成員啦！Verification finished! You are now Cat Dog Workshop new member!', ephemeral=True)

# ---------- /say 指令 ----------
@bot.tree.command(name='say', description='Bot 重複你嘅訊息（用 | 代表換行）Bot repeats your message (Use | to make a new line)')
async def say(interaction: discord.Interaction, 訊息 Message: str):
    if not interaction.user.guild_permissions.manage_messages:
        await interaction.response.send_message("❌ 你冇權限使用 /say 指令。 You don't have permission to use /say", ephemeral=True)
        return
    訊息 = 訊息.replace('|', '\n')
    await interaction.channel.send(訊息)
    await interaction.response.send_message('✅ 已經發送訊息。 Message sent', ephemeral=True)

# ---------- /notify 指令 ----------
@bot.tree.command(name='notify', description='通知管理員，附上呢個訊息嘅連結')
async def notify(interaction: discord.Interaction):
    user = interaction.user
    channel = interaction.channel

    try:
        await interaction.response.send_message('⏳ 處理中 Processing...', ephemeral=True)
        temp_msg = await interaction.original_response()
        message_link = temp_msg.jump_url
        await temp_msg.delete()
    except:
        await interaction.response.send_message('❌ 無法獲取訊息連結，請稍後再試。 Cannot get message link, try later.', ephemeral=True)
        return

    mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
    if not mod_channel:
        await interaction.followup.send('❌ 搵唔到 #moderator-only 頻道，請通知管理員。 Cannot find @moderator-only channel, notify admins', ephemeral=True)
        return

    roles_to_ping = []
    for role in interaction.guild.roles:
        if role.permissions.read_message_history and not role.is_default():
            roles_to_ping.append(role.mention)

    ping_text = " ".join(roles_to_ping) if roles_to_ping else "（冇角色可以 ping ）"

    embed = discord.Embed(
        title="🔔 有人需要管理員幫手 Someone needs help",
        description=f"{user.mention} 喺 {channel.mention} 要求協助。",
        color=discord.Color.orange()
    )
    embed.add_field(name="📌 訊息連結", value=f"[撳呢度去睇訊息]({message_link})", inline=False)
    embed.set_footer(text=f"使用者 ID: {user.id}")

    await mod_channel.send(f"{ping_text}", embed=embed)
    await interaction.followup.send('✅ 已經通知管理員，請耐心等待。 Admins notified, please be patient.', ephemeral=True)

# ---------- /ping 指令 ----------
@bot.tree.command(name='ping', description='測試 bot 延遲  Test bot ping')
async def ping(interaction: discord.Interaction):
    ms = round(bot.latency * 1000)
    await interaction.response.send_message(f'🏓 Pong! `{ms}ms`', ephemeral=True)

# ---------- /uid 指令 ----------
@bot.tree.command(name='uid', description='顯示你嘅 User ID  Show your User ID')
async def uid(interaction: discord.Interaction):
    user_id = interaction.user.id
    await interaction.response.send_message(f'🆔 你嘅 User ID 係：`{user_id}`  Your user ID is: `{user_id}`', ephemeral=True)

# ---------- /hktime 指令 ----------
@bot.tree.command(name='hktime', description='顯示香港時間  Show Hong Kong time')
async def hktime(interaction: discord.Interaction):
    tz = pytz.timezone('Asia/Hong_Kong')
    now = datetime.now(tz)
    await interaction.response.send_message(f'🕒 香港時間：{now.strftime("%Y-%m-%d %H:%M:%S")}', ephemeral=True)

# ---------- /serverinfo 指令 ----------
@bot.tree.command(name='serverinfo', description='顯示伺服器基本資訊  Show basic server information')
async def serverinfo(interaction: discord.Interaction):
    guild = interaction.guild
    embed = discord.Embed(title=guild.name, color=discord.Color.blue())
    embed.add_field(name='👑 業主 Owner', value=guild.owner.mention, inline=True)
    embed.add_field(name='👥 成員 Members ', value=guild.member_count, inline=True)
    embed.add_field(name='📅 建立日期 Creation date', value=guild.created_at.strftime("%Y-%m-%d"), inline=True)
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ---------- /dm 指令 ----------
@bot.tree.command(name='dm', description='發送 DM 俾指定用戶（限管理員）Send a DM to a member')
async def dm(interaction: discord.Interaction, 用戶: discord.User, 訊息 Message: str):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。You have no permission to use this command', ephemeral=True)
        return
    訊息 = 訊息.replace('|', '\n')
    try:
        await 用戶.send(f'📩 來自 {interaction.user.display_name} 嘅訊息：\n{訊息}')
        await interaction.response.send_message(f'✅ 已發送 DM 俾 {用戶.mention} DM sent to {用戶.mention}', ephemeral=True)
    except discord.Forbidden:
        await interaction.response.send_message('❌ 無法發送 DM，對方可能關閉咗私訊。Cannot send DM, user may have toggled off DMs', ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f'❌ 發送失敗 Failed to send：{e}', ephemeral=True)

# ---------- /memberwarn 指令 ----------
@bot.tree.command(name='memberwarn', description='警告一個成員 | Warn a member')
async def memberwarn(interaction: discord.Interaction, 用戶 User: discord.User, 原因 Reason: str):
    if 用戶.id == interaction.user.id:
        await interaction.response.send_message('❌ 唔可以警告自己。 | You cannot warn yourself.', ephemeral=True)
        return
    
    add_warning(用戶.id, interaction.user.id, 原因)
    
    mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
    if mod_channel:
        await mod_channel.send(f'📝 {interaction.user.mention} 警告咗 {用戶.mention} | Warned by {interaction.user.mention}\n📌 原因 | Reason：{原因}')
    
    await interaction.response.send_message(f'✅ 已警告 {用戶.mention} | Warned {用戶.mention}\n📌 佢可以用 `/mywarns` 查看自己嘅警告。 | They can use `/mywarns` to check their warnings.', ephemeral=True)

# ---------- /mywarns 指令 ----------
@bot.tree.command(name='mywarns', description='查看自己嘅警告 | View your warnings')
async def mywarns(interaction: discord.Interaction):
    warnings = get_active_warnings(interaction.user.id)
    
    if not warnings:
        await interaction.response.send_message('✅ 你目前冇任何有效警告。 | You have no active warnings.', ephemeral=True)
        return
    
    message = f'⚠️ 你有 {len(warnings)} 個有效警告： | You have {len(warnings)} active warning(s):\n\n'
    for i, w in enumerate(warnings, 1):
        message += f'{i}. {w["reason"]}（由 <@{w["warner_id"]}> 發出 | issued by <@{w["warner_id"]}>）\n'
    
    await interaction.response.send_message(message, ephemeral=True)

# ---------- /warns 指令 ----------
@bot.tree.command(name='warns', description='查看指定用戶嘅警告（限管理員）| View warnings of a user (admin only)')
async def warns(interaction: discord.Interaction, 用戶 User: discord.User):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission to use this command.', ephemeral=True)
        return
    
    warnings = get_active_warnings(用戶.id)
    
    if not warnings:
        await interaction.response.send_message(f'✅ {用戶.mention} 目前冇任何有效警告。 | {用戶.mention} has no active warnings.', ephemeral=True)
        return
    
    message = f'⚠️ {用戶.mention} 有 {len(warnings)} 個有效警告： | {用戶.mention} has {len(warnings)} active warning(s):\n\n'
    for i, w in enumerate(warnings, 1):
        message += f'{i}. {w["reason"]}（由 <@{w["warner_id"]}> 發出 | issued by <@{w["warner_id"]}>）\n'
    
    await interaction.response.send_message(message, ephemeral=True)

# ---------- /delwarn 指令 ----------
@bot.tree.command(name='delwarn', description='刪除指定用戶嘅一個警告（限管理員）| Delete a warning from a user (admin only)')
async def delwarn(interaction: discord.Interaction, 用戶 User: discord.User, 警告編號 Warning number: int):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission to use this command.', ephemeral=True)
        return
    
    data = load_warnings()
    user_id_str = str(用戶.id)
    
    if user_id_str not in data:
        await interaction.response.send_message(f'❌ {用戶.mention} 冇任何警告紀錄。 | {用戶.mention} has no warning records.', ephemeral=True)
        return
    
    warnings = data[user_id_str]["warnings"]
    index = 警告編號 - 1
    
    if index < 0 or index >= len(warnings):
        await interaction.response.send_message(f'❌ 無效嘅警告編號。有效範圍：1 至 {len(warnings)} | Invalid warning number. Valid range: 1 to {len(warnings)}', ephemeral=True)
        return
    
    deleted = warnings.pop(index)
    save_warnings(data)
    
    await interaction.response.send_message(f'✅ 已刪除 {用戶.mention} 嘅警告：\n📝 {deleted["reason"]}\n（由 <@{deleted["warner_id"]}> 發出）| Deleted warning for {用戶.mention}:\n📝 {deleted["reason"]}\n(issued by <@{deleted["warner_id"]}>)', ephemeral=True)
    
    mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
    if mod_channel:
        await mod_channel.send(f'🗑️ {interaction.user.mention} 刪除咗 {用戶.mention} 嘅一個警告 | {interaction.user.mention} deleted a warning for {用戶.mention}\n📌 原因：{deleted["reason"]}')

# ---------- /warning 指令 ----------
@bot.tree.command(name='warning', description='警告成員 | Warn a member')
async def warning(interaction: discord.Interaction, 用戶 User: discord.User, 原因 Reason: str):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    add_warning(用戶.id, interaction.user.id, 原因)
    await send_dm(用戶, "警告", "永久記錄", 原因)
    await interaction.response.send_message(f'✅ 已警告 {用戶.mention} Warned {用戶.mention}', ephemeral=True)
    
    mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
    if mod_channel:
        await mod_channel.send(f'⚠️ {interaction.user.mention} 警告咗 {用戶.mention}\n📝 原因：{原因} {interaction.user.mention} warned {用戶.mention}\n📝 Reason：{原因}')

# ---------- /timeout 指令 ----------
@bot.tree.command(name='timeout', description='暫時禁言成員 | Timeout a member')
async def timeout(interaction: discord.Interaction, 用戶 User: discord.User, 分鐘 Minute: int, 原因 Reason: str):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    member = interaction.guild.get_member(用戶.id)
    if member:
        duration = datetime.timedelta(minutes=分鐘)
        await member.timeout(duration, reason=原因)
        await send_dm(用戶, "Timeout", f"{分鐘} 分鐘", 原因)
        await interaction.response.send_message(f'✅ 已對 {用戶.mention} 實施 Timeout，為期 {分鐘} 分鐘。', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'🔇 {interaction.user.mention} 對 {用戶.mention} 實施 Timeout {分鐘} 分鐘\n📝 原因：{原因} {interaction.user.mention} timeout {分鐘} applied to {user.mention} 📝 Reason: {原因}')

# ---------- /kick 指令 ----------
from datetime import datetime, timedelta
kicked_users = {}  # 紀錄被踢用戶嘅解鎖時間

@bot.tree.command(name='kick', description='踢出成員 | Kick a member')
async def kick(interaction: discord.Interaction, 用戶 User: discord.User, 原因 Reason: str):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    member = interaction.guild.get_member(用戶.id)
    if member:
        await send_dm(用戶, "Kick", "15 分鐘內不得重新加入", 原因)
        kicked_users[用戶.id] = datetime.now() + timedelta(minutes=15)
        await member.kick(reason=原因)
        await interaction.response.send_message(f'✅ 已踢出 {用戶.mention}，15 分鐘內不得重新加入。You have been kicked out of {user.mention} and cannot rejoin within 15 minutes.', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'👢 {interaction.user.mention} 踢出咗 {用戶.mention}\n📝 原因：{原因}')

# ---------- /mute 指令 ----------
@bot.tree.command(name='mute', description='禁止成員發言（含語音） | Mute a member')
async def mute(interaction: discord.Interaction, 用戶 user: discord.User, 分鐘 Minute: int, 原因 Reason: str):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    member = interaction.guild.get_member(用戶.id)
    if member:
        duration = datetime.timedelta(minutes=分鐘)
        await member.timeout(duration, reason=原因)
        await send_dm(用戶, "Mute", f"{分鐘} 分鐘", 原因)
        await interaction.response.send_message(f'✅ 已對 {用戶.mention} 實施 Mute，為期 {分鐘} 分鐘（含語音頻道）。Mute has been applied to {user.mention} for {分鐘} minutes (including voice channels).', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'🔇 {interaction.user.mention} 對 {用戶.mention} 實施 Mute {分鐘} 分鐘\n📝 原因：{原因} {interaction.user.mention} Mute {分鐘} on {用戶.mention} 📝 Reason: {原因}')

# ---------- /pban 指令 ----------
@bot.tree.command(name='pban', description='封鎖成員 | Ban a member')
async def ban(interaction: discord.Interaction, 用戶 User: discord.User, 原因 Reason: str):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    member = interaction.guild.get_member(用戶.id)
    if member:
        await send_dm(用戶, "Ban", "永久", 原因)
        await member.ban(reason=原因)
        await interaction.response.send_message(f'✅ 已封鎖 Banned {用戶.mention}', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'🔨 {interaction.user.mention} 封鎖咗 {用戶.mention}\n📝 原因：{原因} {interaction.user.mention} has blocked {用戶.mention}\n📝 Reason: {原因}')

# ---------- /timeban 指令 ----------
from datetime import datetime, timedelta

@bot.tree.command(name='timeban', description='限期封鎖成員 | Temp ban a member')
async def timeban(interaction: discord.Interaction, user: discord.User, days: int, hours: int, minutes: int, reason: str):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    total_minutes = days * 1440 + hours * 60 + minutes
    if total_minutes <= 0:
        await interaction.response.send_message('❌ 請輸入有效嘅時間（至少 1 分鐘）。 | Please enter a valid time (at least 1 minute).', ephemeral=True)
        return
    
    duration_str = f"{days}日 {hours}小時 {minutes}分鐘" if days > 0 or hours > 0 or minutes > 0 else "永久"
    duration_en = f"{days}d {hours}h {minutes}m" if days > 0 or hours > 0 or minutes > 0 else "Permanent"
    
    member = interaction.guild.get_member(user.id)
    if member:
        await send_dm(user, "Time Ban", f"{duration_str} ({duration_en})", reason)
        await member.ban(reason=reason)
        
        unban_time = datetime.now() + timedelta(minutes=total_minutes)
        temp_bans[user.id] = unban_time
        
        await interaction.response.send_message(f'✅ 已封鎖 {user.mention} {duration_str}。 | Banned {user.mention} for {duration_en}.', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'🔨 {interaction.user.mention} 封鎖咗 {user.mention} {duration_str} | Banned {user.mention} for {duration_en}\n📝 原因 | Reason：{reason}')

# ---------- /unban 指令 ----------
@bot.tree.command(name='unban', description='解封用戶 | Unban a user')
async def unban(interaction: discord.Interaction, user_id: str, reason: str):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    try:
        uid = int(user_id)
        user = await bot.fetch_user(uid)
        await interaction.guild.unban(user, reason=reason)
        
        if uid in temp_bans:
            del temp_bans[uid]
        
        await send_dm(user, "Unban", "永久 | Permanent", reason)
        await interaction.response.send_message(f'✅ 已解封 {user.name} | Unbanned {user.name}', ephemeral=True)
        
        mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
        if mod_channel:
            await mod_channel.send(f'🔓 {interaction.user.mention} 解封咗 {user.name} | Unbanned {user.name}\n📝 原因 | Reason：{reason}')
    except:
        await interaction.response.send_message('❌ 無效嘅用戶 ID 或無法解封。 | Invalid user ID or unable to unban.', ephemeral=True)

# ---------- /unkick 指令 ----------
@bot.tree.command(name='unkick', description='允許被踢用戶重新加入 | Allow kicked user to rejoin')
async def unkick(interaction: discord.Interaction, user_id: str, reason: str):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message('❌ 你冇權限使用此指令。 | You do not have permission.', ephemeral=True)
        return
    
    try:
        uid = int(user_id)
        if uid in kicked_users:
            del kicked_users[uid]
            await interaction.response.send_message(f'✅ 已移除 {uid} 嘅踢出限制，可重新加入。 | Removed kick restriction for {uid}.', ephemeral=True)
            
            mod_channel = discord.utils.get(interaction.guild.text_channels, name='moderator-only')
            if mod_channel:
                await mod_channel.send(f'🔓 {interaction.user.mention} 移除咗 {uid} 嘅踢出限制 | Removed kick restriction for {uid}\n📝 原因 | Reason：{reason}')
        else:
            await interaction.response.send_message('❌ 此用戶沒有被踢出限制或限制已過期。 | This user has no active kick restriction.', ephemeral=True)
    except:
        await interaction.response.send_message('❌ 無效嘅用戶 ID。 | Invalid user ID.', ephemeral=True)

# ---------- /avatar 指令 ----------
@bot.tree.command(name='avatar', description='顯示指定用戶嘅頭像 | Show a user\'s avatar')
async def avatar(interaction: discord.Interaction, 用戶: discord.User = None):
    # 如果冇指定用戶，就顯示自己
    if 用戶 is None:
        用戶 = interaction.user
    
    # 攞用戶頭像 URL（最大圖片）
    avatar_url = 用戶.display_avatar.url
    
    # 建立 embed
    embed = discord.Embed(title=f'{用戶.display_name} 嘅頭像 Profile picture', color=discord.Color.blue())
    embed.set_image(url=avatar_url)
    embed.set_footer(text=f'User ID: {用戶.id}')
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ---------- /userinfo 指令 ----------
@bot.tree.command(name='userinfo', description='顯示用戶詳細資料 | Show user info')
async def userinfo(interaction: discord.Interaction, 用戶 User: discord.User = None):
    if 用戶 is None:
        用戶 = interaction.user
    
    member = interaction.guild.get_member(用戶.id)
    
    embed = discord.Embed(title=f'📄 {用戶.display_name}', color=discord.Color.green())
    embed.add_field(name='🆔 User ID', value=用戶.id, inline=True)
    embed.add_field(name='📅 加入 Discord Join Discord', value=用戶.created_at.strftime("%Y-%m-%d"), inline=True)
    
    if member:
        embed.add_field(name='📥 加入伺服器  Joined server', value=member.joined_at.strftime("%Y-%m-%d"), inline=True)
        roles = [role.mention for role in member.roles if role.name != '@everyone']
        embed.add_field(name='🎭 身份組 Role', value=', '.join(roles) if roles else '無', inline=False)
    
    embed.set_thumbnail(url=用戶.display_avatar.url)
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ---------- /servericon 指令 ----------
@bot.tree.command(name='servericon', description='顯示伺服器圖示 | Show server icon')
async def servericon(interaction: discord.Interaction):
    guild = interaction.guild
    if guild.icon:
        embed = discord.Embed(title=f'{guild.name} 嘅伺服器圖示 Server picture ', color=discord.Color.gold())
        embed.set_image(url=guild.icon.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message('❌ 呢個伺服器冇設定圖示。 This server has no picture', ephemeral=True)

# ---------- /roll 指令 ----------
import random

@bot.tree.command(name='roll', description='擲骰子 | Roll dice')
async def roll(interaction: discord.Interaction, 骰子面數 Dice face: int = 6):
    if 骰子面數 < 2:
        await interaction.response.send_message('❌ 骰子面數最少要 2。Dice faces must have at least 2', ephemeral=True)
        return
    result = random.randint(1, 骰子面數)
    await interaction.response.send_message(f'🎲 你擲咗一顆 {骰子面數} 面骰，結果係：**{result}** You threw a {骰子面數} face dice, results are: **{result}**', ephemeral=True)

# ---------- /flip 指令 ----------
@bot.tree.command(name='flip', description='擲銀幣 | Flip a coin')
async def flip(interaction: discord.Interaction):
    result = random.choice(['公', '字'])
    await interaction.response.send_message(f'🪙 擲銀幣結果 Coin flip results：**{result}**', ephemeral=True)

# ---------- /choose 指令 ----------
@bot.tree.command(name='choose', description='幫你隨機揀一個選項 | Choose randomly')
async def choose(interaction: discord.Interaction, 選項: str):
    選項列表 = [opt.strip() for opt in 選項.split('|')]
    if len(選項列表) < 2:
        await interaction.response.send_message('❌ 請提供至少兩個選項，用 | 分隔。例如：蘋果 | 橙 | 香蕉 Please give at least two options, use | for different options. Example: Apple | Orange | Banana', ephemeral=True)
        return
    chosen = random.choice(選項列表)
    await interaction.response.send_message(f'🤔 我揀 I choose：**{chosen}**', ephemeral=True)

# ---------- 入 Token ----------
bot.run('DISCORD_TOKEN')