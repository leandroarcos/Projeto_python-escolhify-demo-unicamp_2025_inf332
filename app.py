import chainlit as cl
from dotenv import load_dotenv
from datetime import datetime, timedelta
import json
from typing import Dict, Any

from escolhify.core.config import AppConfig
from escolhify.core.llm_interface import LLMFactory
from escolhify.core.models import UserContext, Product, RecentProduct
from escolhify.core.recommendation_service import RecommendationService
from escolhify.core.product_database import ProductDatabase
from escolhify.core.logger import EscolhifyLogger

# Load environment variables
load_dotenv()

# Initialize configuration and services
config = AppConfig.load()
logger = EscolhifyLogger(level=config.log_level)
product_db = ProductDatabase()

# Initialize LLM and recommendation service
try:
    # Create LLM configuration based on provider
    llm_kwargs = {"model": config.llm.model}
    if config.llm.provider == "ollama":
        if config.llm.base_url:
            llm_kwargs["base_url"] = config.llm.base_url
    elif config.llm.provider in ["openai", "anthropic", "gemini"]:
        if config.llm.api_key:
            llm_kwargs["api_key"] = config.llm.api_key
    
    llm = LLMFactory.create_llm(
        provider=config.llm.provider,
        **llm_kwargs
    )
    recommendation_service = RecommendationService(llm, logger)
    logger.get_logger().info(f"Initialized LLM: {llm.get_provider_name()}")
except Exception as e:
    logger.get_logger().error(f"Failed to initialize LLM: {str(e)}")
    llm = None
    recommendation_service = None


@cl.on_chat_start
async def start():
    """Initialize chat session with user context setup."""
    
    # Create sample user context for demonstration
    user_context = UserContext(
        user_id="demo_user",
        user_description="Tech-savvy professional who works remotely and enjoys gaming in free time. Values productivity and quality over price. Interested in the latest technology trends.",
        preferences={
            "preferred_brands": ["TechCorp", "AudioPro"],
            "categories_of_interest": ["Laptops", "Audio", "Gaming"],
            "max_budget": 1500.00
        },
        budget_range=(200.00, 1500.00)
    )
    
    # Add some sample recent products
    laptop = product_db.get_product_by_id("laptop_2")  # BusinessMax Elite
    headphones = product_db.get_product_by_id("headphones_2")  # SportsBeat Wireless
    
    user_context.add_recent_product(
        laptop, 
        datetime.now() - timedelta(days=30),
        satisfaction_score=4.0,
        feedback="Great for work but could use more power for gaming"
    )
    
    user_context.add_recent_product(
        headphones,
        datetime.now() - timedelta(days=15), 
        satisfaction_score=3.5,
        feedback="Good for workouts but sound quality could be better"
    )
    
    # Store user context in session
    cl.user_session.set("user_context", user_context)
    
    # Welcome message
    welcome_msg = f"""# Welcome to Escolhify! 🛍️

I'm your AI-powered product recommendation assistant. I can help you find the perfect products based on your preferences, usage history, and needs.

**Current LLM Provider:** {llm.get_provider_name() if llm else "❌ Not configured"}

## Your Profile
- **Description:** {user_context.user_description}
- **Budget Range:** ${user_context.budget_range[0]:.2f} - ${user_context.budget_range[1]:.2f}
- **Recent Products:** {len(user_context.recent_products)} products in history

## What I can do:
- 💡 **Get general recommendations:** "Recommend me a product"
- 🔄 **Find upgrades:** "I want to upgrade my laptop"
- 🤝 **Suggest complements:** "What goes well with my recent purchases?"
- 💰 **Budget-friendly options:** "What's the best under $500?"
- 🔍 **Category-specific:** "Show me audio products"

Try asking me for a recommendation!"""

    await cl.Message(content=welcome_msg).send()


@cl.on_message
async def main(message: cl.Message):
    """Handle user messages and generate recommendations."""
    
    if not llm or not recommendation_service:
        await cl.Message(
            content="❌ **LLM not configured!** Please check your environment variables and ensure you have a valid LLM provider set up. See `.env.example` for configuration options."
        ).send()
        return
    
    user_input = message.content.lower().strip()
    user_context = cl.user_session.get("user_context")
    
    if not user_context:
        await cl.Message(
            content="❌ User context not found. Please refresh the page to restart the session."
        ).send()
        return
    
    # Show loading message
    loading_msg = cl.Message(content="🤔 Analyzing your request and generating personalized recommendations...")
    await loading_msg.send()
    
    try:
        # Determine recommendation type based on user input
        available_products = product_db.get_all_products()
        
        if any(word in user_input for word in ["upgrade", "better", "improve"]):
            context_type = "upgrade"
        elif any(word in user_input for word in ["complement", "goes with", "pair", "match"]):
            context_type = "complement"
        elif any(word in user_input for word in ["budget", "cheap", "affordable", "$", "under"]):
            context_type = "budget"
        elif any(word in user_input for word in ["similar", "like", "same"]):
            context_type = "similar"
        else:
            context_type = "general"
        
        # Filter products by category if mentioned
        for category in ["laptop", "smartphone", "audio", "tablet", "wearable", "monitor", "camera"]:
            if category in user_input:
                category_map = {
                    "laptop": "Laptops",
                    "smartphone": "Smartphones", 
                    "audio": "Audio",
                    "tablet": "Tablets",
                    "wearable": "Wearables",
                    "monitor": "Monitors",
                    "camera": "Cameras"
                }
                available_products = product_db.get_products_by_category(category_map.get(category, category))
                break
        
        # Generate recommendation
        recommendation = await recommendation_service.get_contextual_recommendation(
            user_context=user_context,
            available_products=available_products,
            context_type=context_type,
            max_tokens=config.llm.max_tokens,
            temperature=config.llm.temperature
        )
        
        # Format response
        response_content = f"""## 🎯 Personalized Recommendation

{recommendation['recommendation']}

---

**Recommendation Details:**
- **LLM Provider:** {recommendation['llm_provider']}
- **Products Considered:** {recommendation['products_considered']}
- **Context Type:** {context_type.title()}

*Ask me for more specific recommendations or questions about any products!*"""

        # Update the loading message with the recommendation
        loading_msg.content = response_content
        await loading_msg.update()
        
        logger.get_logger().info(f"Generated recommendation for user {user_context.user_id}")
        
    except Exception as e:
        error_msg = f"❌ **Error generating recommendation:** {str(e)}\n\nPlease try again or check the logs for more details."
        loading_msg.content = error_msg
        await loading_msg.update()
        logger.get_logger().error(f"Error in main handler: {str(e)}")


@cl.on_settings_update
async def setup_agent(settings):
    """Handle settings updates (if needed for future features)."""
    pass


if __name__ == "__main__":
    # Chainlit apps should be run with: chainlit run app.py
    # Not by running this file directly
    print("To run this Chainlit app, use: chainlit run app.py")
    print("Make sure you have activated your virtual environment first!")