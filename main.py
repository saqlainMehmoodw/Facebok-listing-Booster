import time
import logging
import sqlite3
import os
from datetime import datetime
from helpers.scraper import Scraper
from helpers.csv_helper import get_data_from_csv
from helpers.listing_helper import update_listings

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_name="marketplace_bot.db"):
        self.db_name = db_name
        self.init_database()

    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Create listings table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                price REAL NOT NULL,
                description TEXT,
                category TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                published_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create bot logs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bot_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message TEXT NOT NULL,
                log_type TEXT DEFAULT 'info',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create daily stats table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date DATE UNIQUE,
                items_published INTEGER DEFAULT 0,
                vehicles_published INTEGER DEFAULT 0,
                total_published INTEGER DEFAULT 0
            )
        ''')

        conn.commit()
        conn.close()
        self.log("Database initialized successfully", "info")

    def log(self, message, log_type="info"):
        """Log message to database"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('INSERT INTO bot_logs (message, log_type) VALUES (?, ?)',
                      (message, log_type))
        conn.commit()
        conn.close()

    def add_listing(self, title, price, description, category):
        """Add listing to database"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO listings (title, price, description, category)
            VALUES (?, ?, ?, ?)
        ''', (title, price, description, category))
        conn.commit()
        listing_id = cursor.lastrowid
        conn.close()
        return listing_id

    def mark_listing_published(self, listing_id):
        """Mark listing as published"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE listings
            SET status = 'published', published_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (listing_id,))
        conn.commit()
        conn.close()

    def get_pending_listings(self, category, limit=5):
        """Get pending listings for a category"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, title, price, description
            FROM listings
            WHERE category = ? AND status = 'pending'
            ORDER BY price ASC
            LIMIT ?
        ''', (category, limit))
        results = cursor.fetchall()
        conn.close()

        listings = []
        for row in results:
            listings.append({
                'id': row[0],
                'title': row[1],
                'price': row[2],
                'description': row[3],
                'category': category
            })
        return listings

    def update_daily_stats(self, items_count=0, vehicles_count=0):
        """Update daily publishing statistics"""
        today = datetime.now().date()
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        # Check if entry exists for today
        cursor.execute('SELECT id FROM daily_stats WHERE date = ?', (today,))
        existing = cursor.fetchone()

        if existing:
            cursor.execute('''
                UPDATE daily_stats
                SET items_published = items_published + ?,
                    vehicles_published = vehicles_published + ?,
                    total_published = total_published + ?
                WHERE date = ?
            ''', (items_count, vehicles_count, items_count + vehicles_count, today))
        else:
            cursor.execute('''
                INSERT INTO daily_stats (date, items_published, vehicles_published, total_published)
                VALUES (?, ?, ?, ?)
            ''', (today, items_count, vehicles_count, items_count + vehicles_count))

        conn.commit()
        conn.close()

    def get_today_stats(self):
        """Get today's publishing statistics"""
        today = datetime.now().date()
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT items_published, vehicles_published, total_published
            FROM daily_stats
            WHERE date = ?
        ''', (today,))
        result = cursor.fetchone()
        conn.close()

        if result:
            return {
                'items_published': result[0],
                'vehicles_published': result[1],
                'total_published': result[2]
            }
        else:
            return {'items_published': 0, 'vehicles_published': 0, 'total_published': 0}

    def get_all_listings(self, category=None):
        """Get all listings with filters"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()

        if category:
            cursor.execute('''
                SELECT id, title, price, description, category, status, published_at, created_at
                FROM listings WHERE category = ? ORDER BY created_at DESC
            ''', (category,))
        else:
            cursor.execute('''
                SELECT id, title, price, description, category, status, published_at, created_at
                FROM listings ORDER BY created_at DESC
            ''')

        results = cursor.fetchall()
        conn.close()

        listings = []
        for row in results:
            listings.append({
                'id': row[0],
                'title': row[1],
                'price': row[2],
                'description': row[3],
                'category': row[4],
                'status': row[5],
                'published_at': row[6],
                'created_at': row[7]
            })
        return listings

def simple_filter_listings(listings):
    """Simple filtering"""
    filtered = []
    for item in listings:
        if not item:
            continue

        title = item.get("title", "").lower()
        try:
            price = float(item.get("price", 0)) if item.get("price") else 0
        except:
            continue

        if any(word in title for word in ["scam", "fake", "test"]):
            continue

        if not (5 <= price <= 5000):
            continue

        if len(title) < 5:
            continue

        filtered.append(item)

    return filtered

def load_listings_into_database(db_manager):
    """Load CSV data into database"""
    print("💾 Loading CSV data into database...")

    # Load items
    items = get_data_from_csv('items')
    if items:
        filtered_items = simple_filter_listings(items)
        for item in filtered_items:
            db_manager.add_listing(
                item.get('title', ''),
                float(item.get('price', 0)),
                item.get('description', ''),
                'item'
            )
        print(f"📥 Loaded {len(filtered_items)} items into database")

    # Load vehicles
    vehicles = get_data_from_csv('vehicles')
    if vehicles:
        filtered_vehicles = simple_filter_listings(vehicles)
        for vehicle in filtered_vehicles:
            db_manager.add_listing(
                vehicle.get('title', ''),
                float(vehicle.get('price', 0)),
                vehicle.get('description', ''),
                'vehicle'
            )
        print(f"📥 Loaded {len(filtered_vehicles)} vehicles into database")

def main():
    """Main bot with database support"""
    scraper = None
    db_manager = DatabaseManager()

    try:
        print("🚀 STARTING FACEBOOK MARKETPLACE BOT WITH DATABASE")
        print("💾 Database: marketplace_bot.db")
        print("=" * 60)

        # Load CSV data into database
        load_listings_into_database(db_manager)

        # Initialize browser
        print("🔄 Starting browser...")
        scraper = Scraper('https://facebook.com')

        # Login
        print("🔐 Setting up login...")
        scraper.add_login_functionality(
            'https://facebook.com',
            'svg[aria-label="Your profile"]',
            'facebook'
        )

        # Wait for manual login
        print("👤 PLEASE LOGIN MANUALLY IN BROWSER")
        print("⏳ Waiting 2 minutes for login...")
        time.sleep(120)

        # Go to marketplace
        print("🏪 Going to Marketplace...")
        scraper.driver.get("https://www.facebook.com/marketplace/you/selling")
        time.sleep(10)

        # Check if we're on marketplace
        current_url = scraper.driver.current_url
        if "marketplace" not in current_url:
            print("❌ Not on marketplace. Please manually go to:")
            print("   https://www.facebook.com/marketplace/you/selling")
            input("Press ENTER after you reach marketplace...")

        # Get today's stats
        today_stats = db_manager.get_today_stats()
        print(f"📊 Today's stats: {today_stats['total_published']} published")

        # Process items from database
        print("📦 PROCESSING ITEMS FROM DATABASE...")
        pending_items = db_manager.get_pending_listings('item', limit=5)
        print(f"📊 Database items: {len(pending_items)} pending")

        items_published = 0
        for i, item in enumerate(pending_items, 1):
            print(f"🔄 Publishing item {i}: {item['title'][:50]}")

            # Convert database item to listing format
            listing_data = {
                'title': item['title'],
                'price': str(item['price']),
                'description': item['description']
            }

            update_listings([listing_data], 'item', scraper)
            db_manager.mark_listing_published(item['id'])
            items_published += 1
            db_manager.log(f"Published item: {item['title']}", "success")
            print("✅ Published successfully!")

            if i < len(pending_items):
                print("⏳ Waiting 30 seconds...")
                time.sleep(30)

        # Process vehicles from database
        print("🚗 PROCESSING VEHICLES FROM DATABASE...")
        pending_vehicles = db_manager.get_pending_listings('vehicle', limit=5)
        print(f"📊 Database vehicles: {len(pending_vehicles)} pending")

        vehicles_published = 0
        for i, vehicle in enumerate(pending_vehicles, 1):
            print(f"🔄 Publishing vehicle {i}: {vehicle['title'][:50]}")

            listing_data = {
                'title': vehicle['title'],
                'price': str(vehicle['price']),
                'description': vehicle['description']
            }

            update_listings([listing_data], 'vehicle', scraper)
            db_manager.mark_listing_published(vehicle['id'])
            vehicles_published += 1
            db_manager.log(f"Published vehicle: {vehicle['title']}", "success")
            print("✅ Published successfully!")

            if i < len(pending_vehicles):
                print("⏳ Waiting 30 seconds...")
                time.sleep(30)

        # Update daily stats
        db_manager.update_daily_stats(items_published, vehicles_published)

        print("🎉 ALL LISTINGS PUBLISHED SUCCESSFULLY!")
        print(f"📈 Today's total: {today_stats['total_published'] + items_published + vehicles_published} listings")
        print("=" * 60)

        # Continuous operation with database
        cycle_count = 0
        while True:
            cycle_count += 1
            print(f"\n🔄 CYCLE {cycle_count} - Checking for new listings...")

            # Check for new CSV data and load into database
            load_listings_into_database(db_manager)

            # Process any new pending listings
            new_items = db_manager.get_pending_listings('item', limit=2)
            new_vehicles = db_manager.get_pending_listings('vehicle', limit=2)

            total_new = len(new_items) + len(new_vehicles)
            if total_new > 0:
                print(f"📦 Found {total_new} new listings to publish")

                # Publish new items
                for item in new_items:
                    print(f"🔄 Publishing new item: {item['title'][:50]}")
                    listing_data = {
                        'title': item['title'],
                        'price': str(item['price']),
                        'description': item['description']
                    }
                    update_listings([listing_data], 'item', scraper)
                    db_manager.mark_listing_published(item['id'])
                    time.sleep(30)

                # Publish new vehicles
                for vehicle in new_vehicles:
                    print(f"🔄 Publishing new vehicle: {vehicle['title'][:50]}")
                    listing_data = {
                        'title': vehicle['title'],
                        'price': str(vehicle['price']),
                        'description': vehicle['description']
                    }
                    update_listings([listing_data], 'vehicle', scraper)
                    db_manager.mark_listing_published(vehicle['id'])
                    time.sleep(30)

                # Update stats
                db_manager.update_daily_stats(len(new_items), len(new_vehicles))
                today_stats = db_manager.get_today_stats()
                print(f"📊 Today's total: {today_stats['total_published']} listings")
            else:
                print("ℹ️ No new listings found")

            print("⏳ Next check in 30 minutes...")
            time.sleep(1800)  # 30 minutes

    except KeyboardInterrupt:
        print("\n⏹️ Bot stopped by user")
        db_manager.log("Bot stopped by user", "info")
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        db_manager.log(f"Error: {str(e)}", "error")
    finally:
        if scraper and hasattr(scraper, 'driver'):
            print("🔒 Closing browser...")
            scraper.driver.quit()

def view_database():
    """Function to view database contents"""
    db_manager = DatabaseManager()

    print("\n📊 DATABASE VIEWER")
    print("=" * 50)

    # Show today's stats
    stats = db_manager.get_today_stats()
    print(f"📈 Today's Statistics:")
    print(f"   Items Published: {stats['items_published']}")
    print(f"   Vehicles Published: {stats['vehicles_published']}")
    print(f"   Total Published: {stats['total_published']}")

    # Show all listings
    listings = db_manager.get_all_listings()
    print(f"\n📋 All Listings ({len(listings)} total):")
    for listing in listings[:10]:  # Show first 10
        status_icon = "✅" if listing['status'] == 'published' else "⏳"
        print(f"   {status_icon} {listing['title'][:40]}... - ${listing['price']} - {listing['category']}")

if __name__ == "__main__":
    # Check if user wants to view database
    if len(os.sys.argv) > 1 and os.sys.argv[1] == "view":
        view_database()
    else:
        main()
