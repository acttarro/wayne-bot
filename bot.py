from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    PicklePersistence,
    filters,
)

import copy
import logging
import os
from urllib.parse import urlparse

TOKEN = os.getenv("BOT_TOKEN", "")
PERSISTENCE_FILE = "wayne_store_data.pkl"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

(
    ASK_POST_CONTENT,
    ASK_BUTTON_TEXT,
    ASK_BUTTON_URL,
    ASK_REMOVE_BUTTON,
    ASK_EDIT_BUTTON_SELECT,
    ASK_EDIT_BUTTON_TEXT,
    ASK_EDIT_BUTTON_URL,
    ASK_SAVE_POST_NAME,
    ASK_OPEN_POST_NAME,
    ASK_PUBLISH_TARGET,
) = range(10)

MAX_BUTTONS_PER_ROW = 5

MENU_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["Create Post", "Open Post"],
        ["Preview", "+ button"],
        ["New Row", "Get Buttons"],
        ["Remove Button", "Edit Button"],
        ["Edit Content", "Publish Post"],
        ["/clear", "/cancel"],
        ["Done"],
    ],
    resize_keyboard=True,
)

MENU_BUTTON_TEXTS = {
    "Create Post",
    "Open Post",
    "Preview",
    "+ button",
    "New Row",
    "Remove Button",
    "Edit Button",
    "Edit Content",
    "Publish Post",
    "Get Buttons",
    "Done",
    "/clear",
    "/cancel",
}

START_MESSAGE = """မင်္ဂလာပါ။🌻

WAYNE Store Catalog Bot မှ ကြိုဆိုပါတယ်။🪽

အသုံးပြုပုံ အသေးစိတ်အတွက် /help ကိုနှိပ်ပါ။✍🏻"""

HELP_MESSAGE = """Price List များ ပြုလုပ်ရန် အသုံးပြုနိုင်ပါတယ်။📒

📓အသုံးပြုပုံ :

📌 Create Post ကိုနှိပ်ပါ
📌 Text / Media / Text + Media ပို့ပါ
📌 + Button ကိုနှိပ်ပါ
📌 Button Name ပို့ပါ
📌 Button အတွက် အသုံးပြုမည့် Link ပို့ပါ
📌 New Row ကိုနှိပ်ပြီး အတန်းအသစ် စတင်နိုင်ပါတယ်
📌 တစ်တန်းလျှင် Button အများဆုံး 5 ခု ထည့်နိုင်ပါတယ်
📌 Remove Button / Edit Button တွင် Row,Column (ဥပမာ 1,2) ဖြင့် ရွေးနိုင်ပါတယ်
📌 Done ကိုနှိပ်ပြီး Post Name ပေး၍ Save လုပ်ပါ
📌 Open Post ကိုနှိပ်ပြီး Save ထားသော Post Name ဖြင့် ပြန်ခေါ်ကာ Edit လုပ်နိုင်ပါတယ်။
📌 Publish Post ကိုနှိပ်ပြီး Channel Link၊ Group Link၊ @username သို့မဟုတ် Chat ID ဖြင့် တိုက်ရိုက်ပို့နိုင်ပါတယ်။
📌 Channel တွင်ပို့လျှင် Channel Name ဖြင့်ပြပါမည်။ Group တွင်ပို့လျှင် Telegram သဘောသဘာဝအရ Bot Name ကို ဖျောက်မရပါ။"""


def get_saved_posts(context: ContextTypes.DEFAULT_TYPE) -> dict:
    return context.user_data.setdefault("saved_posts", {})


def get_button_rows(context: ContextTypes.DEFAULT_TYPE) -> list:
    return context.user_data.setdefault("button_rows", [])


def get_buttons(context: ContextTypes.DEFAULT_TYPE) -> list:
    return [button for row in get_button_rows(context) for button in row]


def get_edit_button_index(context: ContextTypes.DEFAULT_TYPE):
    return context.user_data.get("edit_button_index")


def normalize_post_name(name: str) -> str:
    return name.strip()


def is_valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def normalize_target_chat(value: str) -> str:
    raw_value = value.strip()
    if not raw_value:
        return ""

    if raw_value.startswith("@"):
        return raw_value

    if raw_value.startswith("-100") and raw_value[1:].isdigit():
        return raw_value

    parsed = urlparse(raw_value if "://" in raw_value else f"https://{raw_value}")
    if parsed.netloc in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
        path_parts = [part for part in parsed.path.split("/") if part]
        if path_parts:
            first_part = path_parts[0]
            if first_part.startswith("+"):
                return ""
            return f"@{first_part}"

    return raw_value


def is_valid_target_chat(value: str) -> bool:
    if not value:
        return False
    if value.startswith("@") and len(value) > 1:
        return True
    if value.startswith("-100") and value[1:].isdigit():
        return True
    return False


def get_active_post_content(context: ContextTypes.DEFAULT_TYPE):
    post_content = context.user_data.get("post_content")
    if post_content:
        return post_content

    confirmed_post = context.user_data.get("confirmed_post")
    if confirmed_post:
        return confirmed_post.get("post_content")

    return None


def sync_confirmed_post(context: ContextTypes.DEFAULT_TYPE):
    confirmed_post = context.user_data.get("confirmed_post")
    if not confirmed_post:
        return

    confirmed_post["post_content"] = copy.deepcopy(context.user_data.get("post_content"))
    confirmed_post["button_rows"] = copy.deepcopy(context.user_data.get("button_rows", []))


def load_saved_post_into_current(context: ContextTypes.DEFAULT_TYPE, saved_post: dict):
    context.user_data["post_content"] = copy.deepcopy(saved_post.get("post_content"))
    context.user_data["button_rows"] = copy.deepcopy(saved_post.get("button_rows", []))
    context.user_data["confirmed_post"] = {
        "post_content": copy.deepcopy(context.user_data["post_content"]),
        "button_rows": copy.deepcopy(context.user_data["button_rows"]),
    }


def build_inline_keyboard(button_rows: list):
    if not button_rows:
        return None

    keyboard = []
    for row in button_rows:
        if not row:
            continue
        keyboard.append(
            [InlineKeyboardButton(button["text"], url=button["url"]) for button in row[:MAX_BUTTONS_PER_ROW]]
        )

    if not keyboard:
        return None

    return InlineKeyboardMarkup(keyboard)


def build_buttons_grid_text(button_rows: list) -> str:
    lines = []
    for row_index, row in enumerate(button_rows, start=1):
        if not row:
            continue
        lines.append(f"Row {row_index}:")
        for column_index, button in enumerate(row, start=1):
            lines.append(f"  {row_index},{column_index} - {button['text']} -> {button['url']}")
    return "\n".join(lines)


def find_button_position(button_rows: list, flat_index: int):
    current_index = 0
    for row_index, row in enumerate(button_rows):
        for column_index, _button in enumerate(row):
            if current_index == flat_index:
                return row_index, column_index
            current_index += 1
    return None, None


async def send_saved_post(update: Update, context: ContextTypes.DEFAULT_TYPE, title: str):
    message = update.message
    post_content = get_active_post_content(context)
    if not message:
        return

    if not post_content:
        await message.reply_text(
            "Post Content မရှိသေးပါ။ Create Post ကိုအရင်နှိပ်ပြီး Content ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return

    await message.reply_text(title, reply_markup=MENU_KEYBOARD)
    reply_markup = build_inline_keyboard(get_button_rows(context))

    source_chat_id = post_content.get("source_chat_id")
    source_message_id = post_content.get("source_message_id")
    if source_chat_id and source_message_id:
        try:
            await context.bot.copy_message(
                chat_id=message.chat_id,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
                reply_markup=reply_markup,
            )
            return
        except Exception:
            logger.exception("Failed to copy original message, falling back to rebuilt content")

    if post_content["type"] == "text":
        try:
            await message.reply_text(
                post_content["text"],
                entities=post_content.get("entities") or None,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        except Exception:
            logger.exception("Failed to send text with entities, falling back to plain text")
            await message.reply_text(
                post_content["text"],
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        return

    if post_content["type"] == "photo":
        try:
            await message.reply_photo(
                photo=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                caption_entities=post_content.get("caption_entities") or None,
                reply_markup=reply_markup,
            )
        except Exception:
            logger.exception("Failed to send photo with caption entities, falling back to plain caption")
            await message.reply_photo(
                photo=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                reply_markup=reply_markup,
            )
        return

    if post_content["type"] == "video":
        try:
            await message.reply_video(
                video=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                caption_entities=post_content.get("caption_entities") or None,
                reply_markup=reply_markup,
            )
        except Exception:
            logger.exception("Failed to send video with caption entities, falling back to plain caption")
            await message.reply_video(
                video=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                reply_markup=reply_markup,
            )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(START_MESSAGE, reply_markup=MENU_KEYBOARD)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_MESSAGE, reply_markup=MENU_KEYBOARD)


async def support_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Bot နဲ့ပတ်သက်ပြီး သိချင်တာရှိရင် @acttarro မှာ မေးမြန်းနိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )


async def create_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("pending_button_text", None)
    context.user_data.pop("pending_edit_button_text", None)
    context.user_data.pop("edit_button_index", None)
    context.user_data["post_content"] = None
    context.user_data["button_rows"] = []
    context.user_data.pop("confirmed_post", None)
    await update.message.reply_text(
        "Post အတွက် Text သို့မဟုတ် Media ပေးပို့ပါ။\n\nဥပမာ :\n1. Text 📝\n2. Media🌠\n3. Text 📝 + Media 🌠",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_POST_CONTENT


async def edit_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_active_post_content(context):
        await update.message.reply_text(
            "Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    context.user_data.pop("pending_button_text", None)
    await update.message.reply_text(
        "အသစ်ပြောင်းမည့် Post Content ကိုပို့ပါ။\n\nText / Photo / Video / Media + Caption ပို့နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_POST_CONTENT


async def new_row(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_active_post_content(context):
        await update.message.reply_text(
            "Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)

    if not button_rows:
        button_rows.append([])
        await update.message.reply_text(
            "Row 1 ကို စတင်လိုက်ပါပြီ။ ယခု + button ကိုနှိပ်ပြီး Button ထည့်နိုင်ပါတယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    if not button_rows[-1]:
        await update.message.reply_text(
            "လက်ရှိ Row အလွတ်တစ်ခု ရှိနေပြီးသားပါ။ ယခု + button ကိုနှိပ်ပြီး Button ထည့်နိုင်ပါတယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows.append([])
    await update.message.reply_text(
        f"Row {len(button_rows)} ကို စတင်လိုက်ပါပြီ။ ယခု + button ကိုနှိပ်ပြီး Button ထည့်နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    return ConversationHandler.END


async def open_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    saved_posts = get_saved_posts(context)
    if not saved_posts:
        await update.message.reply_text(
            "Save ထားသော Post မရှိသေးပါ။ Done ကိုနှိပ်ပြီး Post Name ပေးကာ Save လုပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    post_names = "\n".join([f"- {name}" for name in saved_posts.keys()])
    await update.message.reply_text(
        "ဖွင့်ချင်သော Post Name ကိုပို့ပါ။\n\nSaved Posts:\n" + post_names,
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_OPEN_POST_NAME


async def save_open_post_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Post Name ကို စာသားဖြင့်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_OPEN_POST_NAME

    post_name = normalize_post_name(message.text)
    if not post_name:
        await message.reply_text(
            "Post Name ကို အလွတ်မထားရပါ။ ပြန်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_OPEN_POST_NAME

    if post_name == "+ button":
        return await create_button(update, context)

    if post_name == "New Row":
        return await new_row(update, context)

    if post_name == "Publish Post":
        return await publish_post(update, context)

    saved_posts = get_saved_posts(context)
    saved_post = saved_posts.get(post_name)
    if not saved_post:
        post_names = "\n".join([f"- {name}" for name in saved_posts.keys()])
        await message.reply_text(
            "ကိုက်ညီသော Post Name မတွေ့ပါ။ ပြန်စစ်ပြီး ပို့ပါ။\n\nSaved Posts:\n" + post_names,
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_OPEN_POST_NAME

    load_saved_post_into_current(context, saved_post)
    await message.reply_text(
        f"Post '{post_name}' ကို ဖွင့်ပြီးပါပြီ။ ယခု Preview ကြည့်နိုင်သလို Edit လည်း လုပ်နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    await send_saved_post(update, context, f"ဖွင့်ထားသော Post : {post_name}")
    return ConversationHandler.END


async def save_post_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message:
        return ASK_POST_CONTENT

    if message.text and message.text.strip() in MENU_BUTTON_TEXTS:
        await message.reply_text(
            "Post အတွက် Text သို့မဟုတ် Media ပေးပို့ပါ။\n\nဥပမာ :\n1. Text 📝\n2. Media🌠\n3. Text 📝 + Media 🌠",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_POST_CONTENT

    if message.photo:
        context.user_data["post_content"] = {
            "type": "photo",
            "file_id": message.photo[-1].file_id,
            "caption": message.caption or "",
            "caption_entities": copy.deepcopy(message.caption_entities or []),
            "source_chat_id": message.chat_id,
            "source_message_id": message.message_id,
        }
    elif message.video:
        context.user_data["post_content"] = {
            "type": "video",
            "file_id": message.video.file_id,
            "caption": message.caption or "",
            "caption_entities": copy.deepcopy(message.caption_entities or []),
            "source_chat_id": message.chat_id,
            "source_message_id": message.message_id,
        }
    elif message.text is not None:
        context.user_data["post_content"] = {
            "type": "text",
            "text": message.text,
            "entities": copy.deepcopy(message.entities or []),
            "source_chat_id": message.chat_id,
            "source_message_id": message.message_id,
        }
    else:
        await message.reply_text(
            "Text၊ Photo သို့မဟုတ် Video ကိုပို့ပါ။ Premium Emoji ပါသော Text လည်း ပို့နိုင်ပါတယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_POST_CONTENT

    sync_confirmed_post(context)
    await message.reply_text(
        "Content ကို သိမ်းဆည်းပြီးပါပြီ။ ယခု + button ကိုနှိပ်ပြီး Button ထည့်နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    await send_saved_post(update, context, "Current Preview🌁")
    return ConversationHandler.END


async def create_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_active_post_content(context):
        await update.message.reply_text(
            "Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)
    if button_rows and button_rows[-1] and len(button_rows[-1]) >= MAX_BUTTONS_PER_ROW:
        await update.message.reply_text(
            "လက်ရှိ Row တွင် Button 5 ခု ပြည့်နေပါပြီ။ New Row ကိုနှိပ်ပြီး အတန်းအသစ် စတင်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    context.user_data.pop("pending_button_text", None)
    await update.message.reply_text(
        "သုံးမည့် Button Name ပို့ပါ။\n\nဥပမာ : MLBB My/Sg Price",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_BUTTON_TEXT


async def save_button_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Button Name မမှန်ပါ။ စာသားဖြင့်သာ ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_BUTTON_TEXT

    button_text = message.text.strip()
    if not button_text:
        await message.reply_text(
            "Button Name ကို အလွတ်မထားရပါ။ ပြန်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_BUTTON_TEXT

    context.user_data["pending_button_text"] = button_text
    await message.reply_text(
        "Button အတွက် သုံးမည့်  Link ပို့ပါ။\n\nဥပမာ: https://t.me/acttarro",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_BUTTON_URL


async def save_button_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Valid ဖြစ်သော Link ပို့ပါ။\n\nhttp:// (သို့) https:// ဖြင့် စသော Link များဖြစ်ရမည်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_BUTTON_URL

    button_url = message.text.strip()
    if not is_valid_url(button_url):
        await message.reply_text(
            "Valid ဖြစ်သော Link ပို့ပါ။\n\nhttp:// (သို့) https:// ဖြင့် စသော Link များဖြစ်ရမည်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_BUTTON_URL

    button_text = context.user_data.get("pending_button_text")
    if not button_text:
        await message.reply_text(
            "Button Name မတွေ့ပါ။ + button ကို ပြန်နှိပ်ပြီး အသစ်စလုပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)
    if not button_rows:
        button_rows.append([])

    if len(button_rows[-1]) >= MAX_BUTTONS_PER_ROW:
        await message.reply_text(
            "လက်ရှိ Row တွင် Button 5 ခု ပြည့်နေပါပြီ။ New Row ကိုနှိပ်ပြီး အတန်းအသစ် စတင်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows[-1].append({"text": button_text, "url": button_url})
    context.user_data.pop("pending_button_text", None)

    sync_confirmed_post(context)

    await message.reply_text(
        "Button ကို သိမ်းဆည်းပြီးပါပြီ။ + button ဖြင့် နောက်ထပ်ထည့်နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    await send_saved_post(update, context, "Updated Preview⏳")
    return ConversationHandler.END


async def remove_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = get_buttons(context)
    if not buttons:
        await update.message.reply_text(
            "Button မရှိသေးပါ။ + button ကိုနှိပ်ပြီး အရင်ထည့်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)
    await update.message.reply_text(
        "ဖျက်လိုသော Button ၏ Row,Column ကိုပို့ပါ။\n\nဥပမာ : 2,3\n\n" + build_buttons_grid_text(button_rows),
        reply_markup=MENU_KEYBOARD,
        disable_web_page_preview=True,
    )
    return ASK_REMOVE_BUTTON


async def save_remove_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "ဖျက်လိုသော Button ၏ Row,Column ကို စာသားဖြင့်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_REMOVE_BUTTON

    button_rows = get_button_rows(context)
    buttons = get_buttons(context)
    if not buttons:
        await message.reply_text(
            "Button မရှိတော့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    raw_value = message.text.strip()
    cleaned_value = raw_value.replace(" ", "")
    if "," not in cleaned_value:
        await message.reply_text(
            "Row,Column ပုံစံဖြင့်ပို့ပါ။ ဥပမာ - 2,3",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_REMOVE_BUTTON

    row_part, column_part = cleaned_value.split(",", 1)
    if not row_part.isdigit() or not column_part.isdigit():
        await message.reply_text(
            "Row,Column ပုံစံဖြင့်ပို့ပါ။ ဥပမာ - 2,3",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_REMOVE_BUTTON

    row_index = int(row_part) - 1
    column_index = int(column_part) - 1

    if row_index < 0 or row_index >= len(button_rows):
        await message.reply_text(
            f"မှန်ကန်သော Row ကိုပို့ပါ။ 1 မှ {len(button_rows)} အတွင်း ဖြစ်ရပါမယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_REMOVE_BUTTON

    if column_index < 0 or column_index >= len(button_rows[row_index]):
        await message.reply_text(
            f"မှန်ကန်သော Column ကိုပို့ပါ။ Row {row_index + 1} တွင် 1 မှ {len(button_rows[row_index])} အတွင်း ဖြစ်ရပါမယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_REMOVE_BUTTON

    removed_button = button_rows[row_index].pop(column_index)
    if not button_rows[row_index]:
        button_rows.pop(row_index)

    sync_confirmed_post(context)
    await message.reply_text(
        f"ဖျက်ပြီးသော Button : {removed_button['text']}",
        reply_markup=MENU_KEYBOARD,
    )
    await send_saved_post(update, context, "Button ဖျက်ပြီးသော Preview")
    return ConversationHandler.END


async def edit_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = get_buttons(context)
    if not buttons:
        await update.message.reply_text(
            "Button မရှိသေးပါ။ + button ကိုနှိပ်ပြီး အရင်ထည့်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)
    await update.message.reply_text(
        "ပြင်လိုသော Button ၏ Row,Column ကိုပို့ပါ။\n\nဥပမာ : 1,2\n\n" + build_buttons_grid_text(button_rows),
        reply_markup=MENU_KEYBOARD,
        disable_web_page_preview=True,
    )
    return ASK_EDIT_BUTTON_SELECT


async def save_edit_button_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "ပြင်လိုသော Button ၏ Row,Column ကို စာသားဖြင့်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_SELECT

    button_rows = get_button_rows(context)
    buttons = get_buttons(context)
    if not buttons:
        await message.reply_text(
            "Button မရှိတော့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    raw_value = message.text.strip()
    cleaned_value = raw_value.replace(" ", "")
    if "," not in cleaned_value:
        await message.reply_text(
            "Row,Column ပုံစံဖြင့်ပို့ပါ။ ဥပမာ - 1,2",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_SELECT

    row_part, column_part = cleaned_value.split(",", 1)
    if not row_part.isdigit() or not column_part.isdigit():
        await message.reply_text(
            "Row,Column ပုံစံဖြင့်ပို့ပါ။ ဥပမာ - 1,2",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_SELECT

    row_index = int(row_part) - 1
    column_index = int(column_part) - 1

    if row_index < 0 or row_index >= len(button_rows):
        await message.reply_text(
            f"မှန်ကန်သော Row ကိုပို့ပါ။ 1 မှ {len(button_rows)} အတွင်း ဖြစ်ရပါမယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_SELECT

    if column_index < 0 or column_index >= len(button_rows[row_index]):
        await message.reply_text(
            f"မှန်ကန်သော Column ကိုပို့ပါ။ Row {row_index + 1} တွင် 1 မှ {len(button_rows[row_index])} အတွင်း ဖြစ်ရပါမယ်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_SELECT

    flat_index = 0
    for current_row_index, row in enumerate(button_rows):
        for current_column_index, _button in enumerate(row):
            if current_row_index == row_index and current_column_index == column_index:
                context.user_data["edit_button_index"] = flat_index
                await message.reply_text(
                    "အသစ်ပြောင်းမည့် Button Name ကိုပို့ပါ။",
                    reply_markup=MENU_KEYBOARD,
                )
                return ASK_EDIT_BUTTON_TEXT
            flat_index += 1

    await message.reply_text(
        "Edit လုပ်မည့် Button Data မတွေ့ပါ။ Edit Button ကို ပြန်နှိပ်ပြီး အသစ်စလုပ်ပါ။",
        reply_markup=MENU_KEYBOARD,
    )
    return ConversationHandler.END


async def save_edit_button_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Button Name မမှန်ပါ။ စာသားဖြင့်သာ ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_TEXT

    button_text = message.text.strip()
    if not button_text:
        await message.reply_text(
            "Button Name ကို အလွတ်မထားရပါ။ ပြန်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_TEXT

    context.user_data["pending_edit_button_text"] = button_text
    await message.reply_text(
        "အသစ်ပြောင်းမည့် Link ကိုပို့ပါ။\n\nဥပမာ : https://t.me/acttarro",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_EDIT_BUTTON_URL


async def save_edit_button_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Valid ဖြစ်သော Link ပို့ပါ။\n\nhttp:// (သို့) https:// ဖြင့် စသော Link များဖြစ်ရမည်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_URL

    button_url = message.text.strip()
    if not is_valid_url(button_url):
        await message.reply_text(
            "Valid ဖြစ်သော Link ပို့ပါ။\n\nhttp:// (သို့) https:// ဖြင့် စသော Link များဖြစ်ရမည်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_EDIT_BUTTON_URL

    buttons = get_buttons(context)
    index = get_edit_button_index(context)
    button_text = context.user_data.get("pending_edit_button_text")

    if index is None or index < 0 or index >= len(buttons) or not button_text:
        context.user_data.pop("edit_button_index", None)
        context.user_data.pop("pending_edit_button_text", None)
        await message.reply_text(
            "Edit လုပ်မည့် Button Data မတွေ့ပါ။ Edit Button ကို ပြန်နှိပ်ပြီး အသစ်စလုပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows = get_button_rows(context)
    row_index, column_index = find_button_position(button_rows, index)
    if row_index is None or column_index is None:
        context.user_data.pop("edit_button_index", None)
        context.user_data.pop("pending_edit_button_text", None)
        await message.reply_text(
            "Edit လုပ်မည့် Button Data မတွေ့ပါ။ Edit Button ကို ပြန်နှိပ်ပြီး အသစ်စလုပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    button_rows[row_index][column_index] = {"text": button_text, "url": button_url}
    context.user_data.pop("edit_button_index", None)
    context.user_data.pop("pending_edit_button_text", None)

    sync_confirmed_post(context)

    await message.reply_text(
        "Button ကို ပြင်ဆင်ပြီးပါပြီ။",
        reply_markup=MENU_KEYBOARD,
    )
    await send_saved_post(update, context, "Button ပြင်ပြီးသော Preview")
    return ConversationHandler.END


async def preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_saved_post(update, context, "Preview")


async def get_buttons_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = get_buttons(context)
    if not buttons:
        await update.message.reply_text(
            "Button မရှိသေးပါ။ + button ကိုနှိပ်ပြီး ထည့်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return

    lines = build_buttons_grid_text(get_button_rows(context))
    await update.message.reply_text(
        "Save ထားသော Buttons :\n\n" + lines,
        reply_markup=MENU_KEYBOARD,
        disable_web_page_preview=True,
    )


async def publish_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    post_content = get_active_post_content(context)
    if not post_content:
        await update.message.reply_text(
            "Publish လုပ်မည့် Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "တင်မည့် Channel Link၊ Group Link၊ Username သို့မဟုတ် Chat ID ကိုပို့ပါ။\n\nဥပမာ :\n\n📌@acttarro\n📌https://t.me/acttarro\n📌5334246073",
        reply_markup=MENU_KEYBOARD,
        disable_web_page_preview=True,
    )
    return ASK_PUBLISH_TARGET


async def save_publish_target(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Channel Link၊ Group Link၊ @username သို့မဟုတ် Chat ID ကို စာသားဖြင့်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_PUBLISH_TARGET

    post_content = get_active_post_content(context)
    if not post_content:
        await update.message.reply_text(
            "Publish လုပ်မည့် Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    target_chat = normalize_target_chat(message.text)
    if not is_valid_target_chat(target_chat):
        await update.message.reply_text(
            "မှန်ကန်သော Channel Link၊ Group Link၊ @username သို့မဟုတ် Chat ID ကိုပို့ပါ။\n\nဥပမာ :\n@wayneprices\nhttps://t.me/wayneprices\n-1001234567890\n\nသတိပြုရန် - Private invite link (ဥပမာ https://t.me/+xxxx) များကို တိုက်ရိုက်အသုံးမပြုနိုင်ပါ။",
            reply_markup=MENU_KEYBOARD,
            disable_web_page_preview=True,
        )
        return ASK_PUBLISH_TARGET

    reply_markup = build_inline_keyboard(get_button_rows(context))
    source_chat_id = post_content.get("source_chat_id")
    source_message_id = post_content.get("source_message_id")

    try:
        if source_chat_id and source_message_id:
            await context.bot.copy_message(
                chat_id=target_chat,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
                reply_markup=reply_markup,
            )
        elif post_content["type"] == "text":
            await context.bot.send_message(
                chat_id=target_chat,
                text=post_content["text"],
                entities=post_content.get("entities") or None,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        elif post_content["type"] == "photo":
            await context.bot.send_photo(
                chat_id=target_chat,
                photo=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                caption_entities=post_content.get("caption_entities") or None,
                reply_markup=reply_markup,
            )
        elif post_content["type"] == "video":
            await context.bot.send_video(
                chat_id=target_chat,
                video=post_content["file_id"],
                caption=post_content.get("caption", "") or None,
                caption_entities=post_content.get("caption_entities") or None,
                reply_markup=reply_markup,
            )
        else:
            await update.message.reply_text(
                "Publish မလုပ်နိုင်သော Content Type ဖြစ်နေပါတယ်။",
                reply_markup=MENU_KEYBOARD,
            )
            return ConversationHandler.END
    except TelegramError:
        logger.exception("Failed to publish post")
        await update.message.reply_text(
            "Post ကို မပို့နိုင်ပါ။ Bot ကို target Channel/Group တွင် admin/member အဖြစ်ထည့်ထားကြောင်းနှင့် Link/Username/Chat ID မှန်ကန်ကြောင်း စစ်ပါ။\n\nမှတ်ချက် - Group တွင်ပို့ပါက Bot Name ကို Telegram က ပြပါမည်။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    await update.message.reply_text(
        f"Post ကို {target_chat} သို့ အောင်မြင်စွာ ပို့ပြီးပါပြီ။\n\nမှတ်ချက် - Group တွင်ပို့လျှင် Bot Name ပြမည်ဖြစ်ပြီး Channel တွင်ပို့လျှင် Channel Name ဖြင့်ပြပါမည်။",
        reply_markup=MENU_KEYBOARD,
    )
    return ConversationHandler.END


async def done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    post_content = get_active_post_content(context)
    if not post_content:
        await update.message.reply_text(
            "Post Content မရှိသေးပါ။ Create Post ကို အရင်နှိပ်ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    context.user_data["post_content"] = copy.deepcopy(post_content)
    context.user_data["button_rows"] = copy.deepcopy(get_button_rows(context))
    context.user_data["confirmed_post"] = {
        "post_content": copy.deepcopy(context.user_data["post_content"]),
        "button_rows": copy.deepcopy(context.user_data["button_rows"]),
    }

    await send_saved_post(update, context, "Final Post ✅")
    await update.message.reply_text(
        "ဒီ Post ကို Save လုပ်ရန် Post Name ပို့ပါ။\n\nဥပမာ:\nMy Game List",
        reply_markup=MENU_KEYBOARD,
    )
    return ASK_SAVE_POST_NAME


async def save_post_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        await update.message.reply_text(
            "Post Name ကို စာသားဖြင့်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_SAVE_POST_NAME

    post_name = normalize_post_name(message.text)
    if not post_name:
        await message.reply_text(
            "Post Name ကို အလွတ်မထားရပါ။ ပြန်ပို့ပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ASK_SAVE_POST_NAME

    if post_name == "+ button":
        return await create_button(update, context)

    if post_name == "New Row":
        return await new_row(update, context)

    if post_name == "Publish Post":
        return await publish_post(update, context)

    post_content = get_active_post_content(context)
    if not post_content:
        await message.reply_text(
            "Save လုပ်မည့် Post Content မရှိသေးပါ။",
            reply_markup=MENU_KEYBOARD,
        )
        return ConversationHandler.END

    saved_posts = get_saved_posts(context)
    saved_posts[post_name] = {
        "post_content": copy.deepcopy(post_content),
        "button_rows": copy.deepcopy(get_button_rows(context)),
    }

    context.user_data["confirmed_post"] = copy.deepcopy(saved_posts[post_name])

    await message.reply_text(
        f"Post '{post_name}' ကို Save လုပ်ပြီးပါပြီ။ Open Post ကိုနှိပ်ပြီး အမည်ဖြင့် ပြန်ခေါ်ကာ Edit လုပ်နိုင်ပါတယ်။",
        reply_markup=MENU_KEYBOARD,
    )
    return ConversationHandler.END


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "လက်ရှိ Post၊ Save ထားသော Posts နှင့် Buttons အားလုံးကို ဖျက်ပြီးပါပြီ။",
        reply_markup=MENU_KEYBOARD,
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("pending_button_text", None)
    context.user_data.pop("edit_button_index", None)
    context.user_data.pop("pending_edit_button_text", None)
    await update.message.reply_text("လုပ်ဆောင်နေမှုကို ပယ်ဖျက်ပြီးပါပြီ။", reply_markup=MENU_KEYBOARD)
    return ConversationHandler.END


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Unhandled exception while processing an update", exc_info=context.error)


async def post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("start", "Bot ဖွင့်ရန်"),
            BotCommand("help", "အသုံးပြုပုံ ကြည့်ရန်"),
            BotCommand("support", "အကူအညီရယူရန်"),
        ]
    )


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is not set.")

    persistence = PicklePersistence(filepath=PERSISTENCE_FILE)
    app = Application.builder().token(TOKEN).persistence(persistence).post_init(post_init).build()

    post_content_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(r"^Create Post$") & ~filters.COMMAND, create_post),
            MessageHandler(filters.Regex(r"^Edit Content$") & ~filters.COMMAND, edit_content),
        ],
        states={
            ASK_POST_CONTENT: [
                MessageHandler(
                    (filters.TEXT | filters.PHOTO | filters.VIDEO) & ~filters.COMMAND,
                    save_post_content,
                )
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="post_content_handler",
        persistent=True,
        allow_reentry=True,
    )

    open_post_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^Open Post$") & ~filters.COMMAND, open_post)],
        states={
            ASK_OPEN_POST_NAME: [
                MessageHandler(filters.Regex(r"^\+ button$") & ~filters.COMMAND, create_button),
                MessageHandler(filters.Regex(r"^New Row$") & ~filters.COMMAND, new_row),
                MessageHandler(filters.Regex(r"^Publish Post$") & ~filters.COMMAND, publish_post),
                MessageHandler(filters.Regex(r"^Preview$") & ~filters.COMMAND, preview),
                MessageHandler(filters.Regex(r"^Open Post$") & ~filters.COMMAND, open_post),
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_open_post_name),
            ],
            ASK_BUTTON_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_text)],
            ASK_BUTTON_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_url)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="open_post_handler",
        persistent=True,
        allow_reentry=True,
    )

    button_builder_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^\+ button$") & ~filters.COMMAND, create_button)],
        states={
            ASK_BUTTON_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_text)],
            ASK_BUTTON_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_url)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="button_builder_handler",
        persistent=True,
        allow_reentry=True,
    )

    remove_button_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^Remove Button$") & ~filters.COMMAND, remove_button)],
        states={
            ASK_REMOVE_BUTTON: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_remove_button)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="remove_button_handler",
        persistent=True,
        allow_reentry=True,
    )

    edit_button_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^Edit Button$") & ~filters.COMMAND, edit_button)],
        states={
            ASK_EDIT_BUTTON_SELECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_edit_button_select)],
            ASK_EDIT_BUTTON_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_edit_button_text)],
            ASK_EDIT_BUTTON_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_edit_button_url)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="edit_button_handler",
        persistent=True,
        allow_reentry=True,
    )

    save_post_name_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^Done$") & ~filters.COMMAND, done)],
        states={
            ASK_SAVE_POST_NAME: [
                MessageHandler(filters.Regex(r"^\+ button$") & ~filters.COMMAND, create_button),
                MessageHandler(filters.Regex(r"^New Row$") & ~filters.COMMAND, new_row),
                MessageHandler(filters.Regex(r"^Publish Post$") & ~filters.COMMAND, publish_post),
                MessageHandler(filters.Regex(r"^Preview$") & ~filters.COMMAND, preview),
                MessageHandler(filters.Regex(r"^Open Post$") & ~filters.COMMAND, open_post),
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_post_name),
            ],
            ASK_BUTTON_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_text)],
            ASK_BUTTON_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_button_url)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="save_post_name_handler",
        persistent=True,
        allow_reentry=True,
    )

    publish_post_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(r"^Publish Post$") & ~filters.COMMAND, publish_post),
        ],
        states={
            ASK_PUBLISH_TARGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_publish_target)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        name="publish_post_handler",
        persistent=True,
        allow_reentry=True,
    )

    app.add_handler(post_content_handler)
    app.add_handler(open_post_handler)
    app.add_handler(button_builder_handler)
    app.add_handler(remove_button_handler)
    app.add_handler(edit_button_handler)
    app.add_handler(save_post_name_handler)
    app.add_handler(publish_post_handler)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("support", support_command))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(MessageHandler(filters.Regex(r"^Preview$") & ~filters.COMMAND, preview))
    app.add_handler(MessageHandler(filters.Regex(r"^Get Buttons$") & ~filters.COMMAND, get_buttons_list))
    app.add_handler(MessageHandler(filters.Regex(r"^New Row$") & ~filters.COMMAND, new_row))
    app.add_handler(MessageHandler(filters.Regex(r"^Publish Post$") & ~filters.COMMAND, publish_post))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()