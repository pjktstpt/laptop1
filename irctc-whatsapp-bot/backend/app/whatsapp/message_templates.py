"""WhatsApp message templates."""

WELCOME_MESSAGE = """🙏 Welcome to IRCTC Tourism Assistant!

I can help you with information about IRCTC tour packages including:
• Package details and itinerary
• Pricing and availability  
• Hotel and accommodation info
• Train/transport details
• Inclusions & exclusions
• Booking conditions

Just ask me about any tour package! For example:
"Tell me about Goa package" or "What are the prices for Kashi Yatra?"

Type *HELP* for more options."""

HELP_MESSAGE = """📋 *IRCTC Tourism Assistant - Help*

You can ask me about:
🏖️ Tour packages by destination
💰 Package prices and charges
📅 Departure dates
🏨 Hotel and accommodation
🚂 Train details
🍽️ Meal inclusions
📋 Itinerary day-by-day
✅ What's included/excluded
📜 Cancellation policy

*Commands:*
HELP - Show this message
LIST - Show available packages
NEW - Start fresh / change package

For package info, just describe what you're looking for!"""

PACKAGE_NOT_FOUND = """I couldn't find a package matching "{query}". 

Please try:
• Using the official package code
• Describing the destination (e.g., "Goa beach tour")
• Asking for the full package list: type *LIST*"""

CLARIFICATION_REQUEST = """I found {count} packages matching your query:

{package_list}

Please reply with the number or package code to select the right one."""

ERROR_MESSAGE = "I'm sorry, I encountered an issue processing your request. Please try again in a moment."

INFO_NOT_AVAILABLE = """I don't have verified information about *{field}* for the *{package_name}* package in my current database.

This information may:
• Not be published in the available documents
• Require checking the official website directly

Please visit: https://www.irctctourism.com/ for the most up-to-date information."""

PACKAGE_LIST_HEADER = "📦 *Available IRCTC Tour Packages:*\n\n"
PACKAGE_LIST_ITEM = "{num}. *{name}* ({code})\n   📍 {destination} | {category}\n\n"
