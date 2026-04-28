import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))

from datetime import datetime, timezone
from bson import ObjectId
from common.mongodb import get_database, init_collections
from common.auth import hash_password


CUISINE_IMAGES = {
    "Italian": "https://images.unsplash.com/photo-1498579150354-977475b7ea0b?w=800",
    "Japanese": "https://images.unsplash.com/photo-1579871494447-9811cf80d66c?w=800",
    "Mexican": "https://images.unsplash.com/photo-1565299585323-38d6b0865b47?w=800",
    "Chinese": "https://images.unsplash.com/photo-1585032226651-759b368d7246?w=800",
    "Indian": "https://images.unsplash.com/photo-1517244683847-7456b63c5969?w=800",
    "French": "https://images.unsplash.com/photo-1550966841-3ee3ad359051?w=800",
    "Thai": "https://images.unsplash.com/photo-1559311648-d46f4d65907c?w=800",
    "Korean": "https://images.unsplash.com/photo-1498654896293-37aacf113fd9?w=800",
    "American": "https://images.unsplash.com/photo-1466978913421-dad2ebd01d17?w=800",
    "Mediterranean": "https://images.unsplash.com/photo-1544124499-58912cbddaad?w=800",
    "Vietnamese": "https://images.unsplash.com/photo-1582450871972-ed5cbdf44c0b?w=800",
    "Southern": "https://images.unsplash.com/photo-1554118811-1e0d58224f24?w=800",
    "Middle Eastern": "https://images.unsplash.com/photo-1524314893100-69bc311e649d?w=800",
    "Seafood": "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?w=800",
    "Filipino": "https://images.unsplash.com/photo-1523905330026-b8bd1f5f320e?w=800",
}
DEFAULT_IMAGE = "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?w=800"


def seed():
    db = get_database()
    init_collections()

    if db.users.count_documents({}) > 0:
        print("Database already seeded. Skipping.")
        return

    print("Seeding database...")
    now = datetime.now(timezone.utc)

    # ─── Users ───
    users = [
        {"name": "Alice Johnson", "email": "alice@example.com", "hashed_password": hash_password("password123"), "role": "user", "city": "San Jose", "state": "CA", "country": "US", "about_me": "Food lover and travel enthusiast!", "created_at": now, "updated_at": now},
        {"name": "Bob Smith", "email": "bob@example.com", "hashed_password": hash_password("password123"), "role": "user", "city": "San Francisco", "state": "CA", "country": "US", "about_me": "Always looking for the best tacos.", "created_at": now, "updated_at": now},
        {"name": "Charlie Owner", "email": "charlie@example.com", "hashed_password": hash_password("password123"), "role": "owner", "city": "San Jose", "state": "CA", "country": "US", "about_me": "Restaurant owner and chef.", "created_at": now, "updated_at": now},
        {"name": "Diana Lee", "email": "diana@example.com", "hashed_password": hash_password("password123"), "role": "user", "city": "Sunnyvale", "state": "CA", "country": "US", "about_me": "Vegan foodie discovering plant-based gems.", "created_at": now, "updated_at": now},
        {"name": "Evan Martinez", "email": "evan@example.com", "hashed_password": hash_password("password123"), "role": "owner", "city": "Santa Clara", "state": "CA", "country": "US", "about_me": "Running the best Mexican restaurant in town!", "created_at": now, "updated_at": now},
    ]
    user_results = db.users.insert_many(users)
    uid = [str(i) for i in user_results.inserted_ids]
    print(f"  Created {len(uid)} users")

    # ─── Restaurants ───
    restaurants_data = [
        # Bay Area (25)
        {"name": "Pasta Palace", "cuisine_type": "Italian", "city": "San Jose", "state": "CA", "zip_code": "95112", "address": "123 Main St, San Jose, CA 95112", "description": "Family-run spot since 1985. Homemade pasta and authentic sauces in a cozy neighborhood setting.", "phone": "(408) 555-0101", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Fri": "11am-10pm", "Sat-Sun": "10am-11pm"}), "amenities": "outdoor seating,wifi,family-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Sushi Zen", "cuisine_type": "Japanese", "city": "San Francisco", "state": "CA", "zip_code": "94103", "address": "456 Market St, San Francisco, CA 94103", "description": "Premium sushi and omakase experience. Fresh fish flown in daily from Tokyo.", "phone": "(415) 555-0102", "price_range": "$$$", "hours_of_operation": json.dumps({"Tue-Sun": "5pm-10pm", "Mon": "Closed"}), "amenities": "fine dining,bar,quiet", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Taco Fiesta", "cuisine_type": "Mexican", "city": "San Jose", "state": "CA", "zip_code": "95125", "address": "789 Willow St, San Jose, CA 95125", "description": "Vibrant Mexican eatery famous for street tacos and homemade margaritas.", "phone": "(408) 555-0103", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "10am-11pm"}), "amenities": "outdoor seating,live music,casual", "owner_id": uid[4], "created_by": uid[4], "is_claimed": True},
        {"name": "Golden Dragon", "cuisine_type": "Chinese", "city": "San Francisco", "state": "CA", "zip_code": "94108", "address": "816 Grant Ave, San Francisco, CA 94108", "description": "Traditional Cantonese dim sum served in a historic Chinatown building.", "phone": "(415) 555-0104", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "9am-9pm"}), "amenities": "family-friendly,large groups,authentic", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Curry House", "cuisine_type": "Indian", "city": "Sunnyvale", "state": "CA", "zip_code": "94086", "address": "210 Hope St, Sunnyvale, CA 94086", "description": "Authentic North Indian cuisine specializing in tandoori dishes and butter chicken.", "phone": "(408) 555-0105", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11:30am-2:30pm, 5pm-10pm"}), "amenities": "delivery,takeout,vegetarian options", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Le Petit Bistro", "cuisine_type": "French", "city": "San Francisco", "state": "CA", "zip_code": "94123", "address": "2180 Union St, San Francisco, CA 94123", "description": "Charming French bistro serving classic dishes like steak frites and onion soup.", "phone": "(415) 555-0106", "price_range": "$$$", "hours_of_operation": json.dumps({"Mon-Sat": "5:30pm-10pm", "Sun": "10am-2pm, 5:30pm-9pm"}), "amenities": "romantic,wine list,outdoor seating", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Bangkok Street", "cuisine_type": "Thai", "city": "San Jose", "state": "CA", "zip_code": "95128", "address": "345 Winchester Blvd, San Jose, CA 95128", "description": "Spicy and authentic Thai street food favorites in a casual setting.", "phone": "(408) 555-0107", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-9:30pm"}), "amenities": "casual,delivery,spicy", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Seoul Kitchen", "cuisine_type": "Korean", "city": "Santa Clara", "state": "CA", "zip_code": "95051", "address": "3050 El Camino Real, Santa Clara, CA 95051", "description": "Traditional Korean BBQ with tabletop grills and a wide variety of banchan.", "phone": "(408) 555-0108", "price_range": "$$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-11pm"}), "amenities": "tabletop grill,family-friendly,large groups", "owner_id": uid[4], "created_by": uid[4], "is_claimed": True},
        {"name": "Green Leaf Cafe", "cuisine_type": "American", "city": "San Jose", "state": "CA", "zip_code": "95110", "address": "550 Almaden Blvd, San Jose, CA 95110", "description": "Eco-friendly cafe specializing in organic salads, wraps, and fresh juices.", "phone": "(408) 555-0109", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sat": "8am-4pm", "Sun": "Closed"}), "amenities": "vegan,wifi,pet-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Mediterranean Grill", "cuisine_type": "Mediterranean", "city": "Palo Alto", "state": "CA", "zip_code": "94301", "address": "420 University Ave, Palo Alto, CA 94301", "description": "Fresh and healthy Mediterranean cuisine with a modern twist.", "phone": "(650) 555-0110", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-10pm"}), "amenities": "outdoor seating,healthy,takeout", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Golden Gate Grill", "cuisine_type": "American", "city": "San Francisco", "state": "CA", "zip_code": "94133", "address": "123 Lombard St, San Francisco, CA 94133", "description": "Classic American grill with iconic views and the best burgers in the city.", "phone": "(415) 555-0123", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-11pm"}), "amenities": "view,bar,tourist-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": True},
        {"name": "Pho Saigon", "cuisine_type": "Vietnamese", "city": "San Jose", "state": "CA", "zip_code": "95122", "address": "888 Story Rd, San Jose, CA 95122", "description": "Authentic Vietnamese beef noodle soup and traditional spring rolls.", "phone": "(408) 555-0888", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "8am-9pm"}), "amenities": "quick service,authentic,family-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Berkeley Bites", "cuisine_type": "American", "city": "Berkeley", "state": "CA", "zip_code": "94704", "address": "2400 Telegraph Ave, Berkeley, CA 94704", "description": "Quirky college-town eatery with massive sandwiches and late-night hours.", "phone": "(510) 555-2400", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "10am-2am"}), "amenities": "late night,casual,wifi", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Oakland Soul", "cuisine_type": "Southern", "city": "Oakland", "state": "CA", "zip_code": "94612", "address": "1500 Broadway, Oakland, CA 94612", "description": "Elevated Southern soul food with live jazz on the weekends.", "phone": "(510) 555-1500", "price_range": "$$", "hours_of_operation": json.dumps({"Wed-Sun": "5pm-10pm", "Mon-Tue": "Closed"}), "amenities": "live music,bar,soul food", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Palo Alto Pizzeria", "cuisine_type": "Italian", "city": "Palo Alto", "state": "CA", "zip_code": "94301", "address": "300 University Ave, Palo Alto, CA 94301", "description": "Thick-crust pizza and fresh pasta near the heart of Stanford.", "phone": "(650) 555-0300", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-10pm"}), "amenities": "delivery,outdoor seating,kid-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Fremont Falafel", "cuisine_type": "Middle Eastern", "city": "Fremont", "state": "CA", "zip_code": "94538", "address": "3900 Mowry Ave, Fremont, CA 94538", "description": "Simple and delicious Middle Eastern staples served fast and hot.", "phone": "(510) 555-3900", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sat": "11am-8pm", "Sun": "Closed"}), "amenities": "casual,takeout,halal", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Sausalito Seafood", "cuisine_type": "Seafood", "city": "Sausalito", "state": "CA", "zip_code": "94965", "address": "100 Bridgeway, Sausalito, CA 94965", "description": "Fresh catch from the bay served with stunning waterfront views.", "phone": "(415) 555-0100", "price_range": "$$$", "hours_of_operation": json.dumps({"Mon-Sun": "11:30am-9pm"}), "amenities": "waterfront,seafood,romantic", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Milpitas Dim Sum", "cuisine_type": "Chinese", "city": "Milpitas", "state": "CA", "zip_code": "95035", "address": "500 Barber Ln, Milpitas, CA 95035", "description": "Classic rolling cart dim sum in a large, lively banquet hall.", "phone": "(408) 555-0500", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Fri": "10:30am-2:30pm, 5pm-9pm", "Sat-Sun": "10am-3pm, 5pm-10pm"}), "amenities": "large groups,authentic,parking", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Campbell Brew Pub", "cuisine_type": "American", "city": "Campbell", "state": "CA", "zip_code": "95008", "address": "50 E Campbell Ave, Campbell, CA 95008", "description": "Local craft beers and elevated pub grub in a historic downtown building.", "phone": "(408) 555-0050", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-12am"}), "amenities": "bar,late night,outdoor seating", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Mountain View Ramen", "cuisine_type": "Japanese", "city": "Mountain View", "state": "CA", "zip_code": "94041", "address": "150 Castro St, Mountain View, CA 94041", "description": "Authentic Japanese ramen with rich broth and handmade noodles.", "phone": "(650) 555-0150", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11:30am-2:30pm, 5:30pm-9:30pm"}), "amenities": "quick service,casual,takeout", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Redwood City Steakhouse", "cuisine_type": "American", "city": "Redwood City", "state": "CA", "zip_code": "94063", "address": "200 Main St, Redwood City, CA 94063", "description": "Prime cuts dry-aged in-house for 28 days. Classic steakhouse experience with a modern California wine selection.", "phone": "(650) 555-0200", "price_range": "$$$$", "hours_of_operation": json.dumps({"Mon-Sat": "5pm-10pm", "Sun": "4pm-9pm"}), "amenities": "fine dining,wine list,private rooms", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Daly City Diner", "cuisine_type": "Filipino", "city": "Daly City", "state": "CA", "zip_code": "94015", "address": "5000 Junipero Serra Blvd, Daly City, CA 94015", "description": "Hearty Filipino comfort food — adobo, sinigang, sisig, and halo-halo. Taste of home in every plate.", "phone": "(650) 555-5000", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "9am-9pm"}), "amenities": "family-friendly,casual,takeout", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Walnut Creek Wine Bar", "cuisine_type": "Mediterranean", "city": "Walnut Creek", "state": "CA", "zip_code": "94596", "address": "1500 Mt Diablo Blvd, Walnut Creek, CA 94596", "description": "Sophisticated wine bar with small plates and a curated selection of European labels.", "phone": "(925) 555-1500", "price_range": "$$$", "hours_of_operation": json.dumps({"Mon-Thu": "4pm-10pm", "Fri-Sat": "4pm-11pm", "Sun": "2pm-9pm"}), "amenities": "wine list,outdoor seating,quiet", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "San Mateo Taqueria", "cuisine_type": "Mexican", "city": "San Mateo", "state": "CA", "zip_code": "94401", "address": "300 S B St, San Mateo, CA 94401", "description": "Authentic and fast Mexican street food. Best super burritos on the Peninsula.", "phone": "(650) 555-0300", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "10am-10pm"}), "amenities": "casual,quick service,authentic", "owner_id": uid[4], "created_by": uid[4], "is_claimed": True},
        {"name": "Cupertino Curry", "cuisine_type": "Indian", "city": "Cupertino", "state": "CA", "zip_code": "95014", "address": "10100 S De Anza Blvd, Cupertino, CA 95014", "description": "South Indian specialties including crispy dosas and spicy biryani.", "phone": "(408) 555-1010", "price_range": "$$", "hours_of_operation": json.dumps({"Mon-Sun": "11am-3pm, 5pm-10pm"}), "amenities": "vegetarian options,takeout,spicy", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        # New York (5)
        {"name": "Manhattan Minestrone", "cuisine_type": "Italian", "city": "New York", "state": "NY", "zip_code": "10012", "address": "150 Prince St, New York, NY 10012", "description": "Charming SoHo spot famous for its name-sake soup and daily handmade pasta specials.", "phone": "(212) 555-0150", "price_range": "$$$", "hours_of_operation": json.dumps({"Mon-Sun": "12pm-11pm"}), "amenities": "romantic,outdoor seating,authentic", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Brooklyn Bagel Co", "cuisine_type": "American", "city": "New York", "state": "NY", "zip_code": "11201", "address": "285 Court St, Brooklyn, NY 11201", "description": "Hand-rolled, kettle-boiled bagels baked fresh every 30 minutes. The quintessential Brooklyn experience.", "phone": "(718) 555-0285", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "6am-4pm"}), "amenities": "quick service,takeout,breakfast", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Harlem Soul Kitchen", "cuisine_type": "Southern", "city": "New York", "state": "NY", "zip_code": "10027", "address": "2150 Frederick Douglass Blvd, New York, NY 10027", "description": "Authentic Southern soul food brought to Harlem. Fried catfish, mac & cheese, and peach cobbler.", "phone": "(212) 555-0201", "price_range": "$$", "hours_of_operation": json.dumps({"Tue-Sun": "11am-10pm", "Mon": "Closed"}), "amenities": "brunch,live music,family-friendly,catering", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Queens Dumpling House", "cuisine_type": "Chinese", "city": "New York", "state": "NY", "zip_code": "11354", "address": "41-28 Main St, Flushing, NY 11354", "description": "Hand-folded dumplings made to order — pan-fried, steamed, or boiled. Lines form early on weekends.", "phone": "(718) 555-0201", "price_range": "$", "hours_of_operation": json.dumps({"Mon-Sun": "9am-9pm"}), "amenities": "quick service,takeout,family-friendly", "owner_id": uid[2], "created_by": uid[2], "is_claimed": False},
        {"name": "Midtown Steakhouse", "cuisine_type": "American", "city": "New York", "state": "NY", "zip_code": "10019", "address": "250 W 51st St, New York, NY 10019", "description": "Classic New York steakhouse with dry-aged prime beef, creamed spinach, and old-school cocktails.", "phone": "(212) 555-0301", "price_range": "$$$$", "hours_of_operation": json.dumps({"Mon-Sat": "5pm-11pm", "Sun": "4pm-10pm"}), "amenities": "fine dining,bar,wine list,private rooms", "owner_id": uid[4], "created_by": uid[4], "is_claimed": True},
    ]

    for r in restaurants_data:
        photo_url = CUISINE_IMAGES.get(r["cuisine_type"], DEFAULT_IMAGE)
        r["photos"] = [{"url": photo_url, "uploaded_by": r["created_by"]}]
        r["average_rating"] = 0.0
        r["review_count"] = 0
        r["created_at"] = now
        r["updated_at"] = now

    restaurant_results = db.restaurants.insert_many(restaurants_data)
    rid = [str(i) for i in restaurant_results.inserted_ids]
    print(f"  Created {len(rid)} restaurants")

    # ─── Reviews ───
    reviews = [
        {"rating": 5.0, "comment": "Best pasta I've ever had!", "user_id": uid[0], "restaurant_id": rid[0], "status": "completed"},
        {"rating": 4.0, "comment": "Great food, lovely atmosphere.", "user_id": uid[1], "restaurant_id": rid[0], "status": "completed"},
        {"rating": 5.0, "comment": "Authentic Italian flavors.", "user_id": uid[3], "restaurant_id": rid[0], "status": "completed"},
        {"rating": 5.0, "comment": "The freshest sushi in town!", "user_id": uid[1], "restaurant_id": rid[1], "status": "completed"},
        {"rating": 4.0, "comment": "Beautiful presentation.", "user_id": uid[3], "restaurant_id": rid[1], "status": "completed"},
        {"rating": 5.0, "comment": "Authentic Mexican street food!", "user_id": uid[0], "restaurant_id": rid[2], "status": "completed"},
        {"rating": 4.0, "comment": "Love the vibrant atmosphere.", "user_id": uid[3], "restaurant_id": rid[2], "status": "completed"},
        {"rating": 4.5, "comment": "Best dim sum in the city!", "user_id": uid[0], "restaurant_id": rid[3], "status": "completed"},
        {"rating": 4.0, "comment": "Incredible butter chicken.", "user_id": uid[3], "restaurant_id": rid[4], "status": "completed"},
        {"rating": 5.0, "comment": "Exquisite French cuisine.", "user_id": uid[1], "restaurant_id": rid[5], "status": "completed"},
    ]
    for r in reviews:
        r["photo_url"] = None
        r["created_at"] = now
        r["updated_at"] = now
    db.reviews.insert_many(reviews)
    print(f"  Created {len(reviews)} reviews")

    # ─── Update ratings ───
    rating_map = {}
    for rv in reviews:
        rid_key = rv["restaurant_id"]
        if rid_key not in rating_map:
            rating_map[rid_key] = []
        rating_map[rid_key].append(rv["rating"])

    for rest_id, ratings in rating_map.items():
        avg = round(sum(ratings) / len(ratings), 2)
        db.restaurants.update_one(
            {"_id": ObjectId(rest_id)},
            {"$set": {"average_rating": avg, "review_count": len(ratings)}}
        )

    # ─── Favourites ───
    favourites = [
        {"user_id": uid[0], "restaurant_id": rid[0], "created_at": now},
        {"user_id": uid[0], "restaurant_id": rid[1], "created_at": now},
        {"user_id": uid[1], "restaurant_id": rid[2], "created_at": now},
        {"user_id": uid[3], "restaurant_id": rid[4], "created_at": now},
    ]
    db.favourites.insert_many(favourites)
    print(f"  Created {len(favourites)} favourites")

    # ─── Preferences ───
    preferences = [
        {"user_id": uid[0], "cuisine_preferences": ["Italian", "Japanese", "Mexican"], "price_range": "$$", "preferred_locations": ["San Jose", "San Francisco"], "search_radius": 15, "dietary_needs": [], "ambiance_preferences": ["Casual", "Romantic"], "sort_preference": "rating", "created_at": now, "updated_at": now},
        {"user_id": uid[3], "cuisine_preferences": ["Indian", "Thai", "American"], "price_range": "$", "preferred_locations": ["Sunnyvale", "San Jose"], "search_radius": 10, "dietary_needs": ["Vegetarian", "Vegan"], "ambiance_preferences": ["Casual", "Family-friendly"], "sort_preference": "rating", "created_at": now, "updated_at": now},
    ]
    db.user_preferences.insert_many(preferences)
    print(f"  Created {len(preferences)} preferences")

    print("Seeding complete! 30 restaurants, 5 users, 10 reviews.")


if __name__ == "__main__":
    seed()
