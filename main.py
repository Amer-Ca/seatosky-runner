import sqlite3
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from geopy.distance import geodesic
from geopy.geocoders import Nominatim
from datetime import datetime
import uvicorn
import time

# --- CONFIGURATION ---
TWILIO_PHONE_NUMBER = "+16045550101"

# --- APP SETUP ---
app = FastAPI(title="Sea to Sky Runner")

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect('runner.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS drivers 
                 (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, vehicle TEXT, status TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS jobs 
                 (id INTEGER PRIMARY KEY, description TEXT, pickup_addr TEXT, 
                  dropoff_addr TEXT, customer_phone TEXT, price REAL, status TEXT, created_at TEXT)''')
    conn.commit()
    conn.close()

init_db()

# --- MODELS ---
class QuoteRequest(BaseModel):
    pickup: str
    dropoff: str

class BookingRequest(BaseModel):
    pickup: str
    dropoff: str
    description: str
    phone: str
    price: float

# --- HELPER: GEOCODING ---
geolocator = Nominatim(user_agent="squamish_runner_app_v2")

def get_lat_long(address):
    try:
        time.sleep(1) # Be polite to API
        search_query = f"{address}, BC, Canada"
        location = geolocator.geocode(search_query)
        if location:
            return (location.latitude, location.longitude)
        return None
    except:
        return None

# --- HELPER: PRICING ---
def calculate_price(pickup_coords, dropoff_coords):
    distance_km = geodesic(pickup_coords, dropoff_coords).km
    # Pricing: $20 Base + $1.50 per KM
    price = 20.0 + (distance_km * 1.50)
    return round(price, 2)

# ==========================================
#               FRONTEND ROUTES
# ==========================================

# 1. CUSTOMER LANDING PAGE (The Website)
@app.get("/", response_class=HTMLResponse)
async def get_home_page():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Sea to Sky Runner 🏔️</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <style>
            body { background-color: #f3f4f6; }
            .hero-bg { background: linear-gradient(to right, #0f172a, #334155); }
        </style>
    </head>
    <body>
        <div class="hero-bg text-white p-8 pb-16 text-center rounded-b-3xl shadow-xl">
            <h1 class="text-3xl font-bold mb-2">Sea to Sky Runner 🚛</h1>
            <p class="text-blue-200 text-sm">Instant furniture delivery from Vancouver to Squamish.</p>
        </div>

        <div class="max-w-md mx-auto -mt-10 px-4">
            <div class="bg-white rounded-2xl shadow-lg p-6">
                
                <div id="step1">
                    <h2 class="text-gray-800 font-bold text-lg mb-4">Where is it coming from?</h2>
                    <div class="space-y-4">
                        <div>
                            <label class="text-xs font-bold text-gray-500 uppercase">Pickup Address</label>
                            <input id="pickup" placeholder="e.g. 123 Main St, Vancouver" class="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl focus:outline-none focus:border-blue-500 transition">
                        </div>
                        <div>
                            <label class="text-xs font-bold text-gray-500 uppercase">Dropoff Address</label>
                            <input id="dropoff" value="Squamish, BC" class="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl" readonly>
                        </div>
                        <button onclick="getQuote()" id="quoteBtn" class="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 rounded-xl shadow-md transition transform active:scale-95">
                            Check Price
                        </button>
                    </div>
                </div>

                <div id="step2" class="hidden space-y-4">
                    <div class="bg-blue-50 p-4 rounded-xl text-center border border-blue-100">
                        <p class="text-gray-500 text-xs uppercase tracking-wide">Estimated Price</p>
                        <p id="priceDisplay" class="text-3xl font-black text-blue-900">$0.00</p>
                        <p class="text-xs text-blue-600 mt-1">Includes driver tip & gas</p>
                    </div>

                    <div>
                        <label class="text-xs font-bold text-gray-500 uppercase">What are we moving?</label>
                        <input id="desc" placeholder="e.g. Blue IKEA Sofa" class="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl">
                    </div>
                    <div>
                        <label class="text-xs font-bold text-gray-500 uppercase">Your Phone Number</label>
                        <input id="phone" type="tel" placeholder="e.g. 604-555-0199" class="w-full p-3 bg-gray-50 border border-gray-200 rounded-xl">
                    </div>

                    <button onclick="submitBooking()" id="bookBtn" class="w-full bg-green-600 hover:bg-green-700 text-white font-bold py-4 rounded-xl shadow-md transition">
                        Book Driver Now
                    </button>
                    <button onclick="resetForm()" class="w-full text-gray-400 text-sm py-2">Start Over</button>
                </div>

                <div id="success" class="hidden text-center py-8">
                    <div class="w-16 h-16 bg-green-100 text-green-600 rounded-full flex items-center justify-center mx-auto mb-4">
                        <svg class="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path></svg>
                    </div>
                    <h3 class="text-xl font-bold text-gray-900">Request Sent!</h3>
                    <p class="text-gray-500 mt-2">We are looking for a driver now. We will text you shortly.</p>
                    <button onclick="location.reload()" class="mt-6 text-blue-600 font-semibold">Book Another</button>
                </div>

            </div>
            
            <div class="mt-8 text-center">
                <p class="text-gray-400 text-xs">Are you a driver? <a href="/driver-signup" class="underline hover:text-gray-600">Join here</a></p>
            </div>
        </div>

        <script>
            let currentPrice = 0;

            async function getQuote() {
                const pickup = document.getElementById('pickup').value;
                const dropoff = document.getElementById('dropoff').value;
                const btn = document.getElementById('quoteBtn');

                if(!pickup) return alert("Please enter a pickup address");

                btn.innerText = "Calculating...";
                btn.disabled = true;

                try {
                    const res = await fetch('/api/quote', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({ pickup, dropoff })
                    });
                    const data = await res.json();

                    if(data.error) {
                        alert("Could not find that address. Try being more specific.");
                        btn.innerText = "Check Price";
                        btn.disabled = false;
                        return;
                    }

                    // Show Step 2
                    currentPrice = data.price;
                    document.getElementById('priceDisplay').innerText = "$" + data.price;
                    document.getElementById('step1').classList.add('hidden');
                    document.getElementById('step2').classList.remove('hidden');

                } catch (e) {
                    alert("Error connecting to server.");
                    btn.innerText = "Check Price";
                    btn.disabled = false;
                }
            }

            async function submitBooking() {
                const desc = document.getElementById('desc').value;
                const phone = document.getElementById('phone').value;
                
                if(!desc || !phone) return alert("Please fill in all fields");

                const btn = document.getElementById('bookBtn');
                btn.innerText = "Sending Request...";
                btn.disabled = true;

                const payload = {
                    pickup: document.getElementById('pickup').value,
                    dropoff: document.getElementById('dropoff').value,
                    description: desc,
                    phone: phone,
                    price: currentPrice
                };

                await fetch('/api/book', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(payload)
                });

                document.getElementById('step2').classList.add('hidden');
                document.getElementById('success').classList.remove('hidden');
            }

            function resetForm() {
                document.getElementById('step2').classList.add('hidden');
                document.getElementById('step1').classList.remove('hidden');
                document.getElementById('quoteBtn').innerText = "Check Price";
                document.getElementById('quoteBtn').disabled = false;
            }
        </script>
    </body>
    </html>
    """

# 2. DRIVER SIGNUP PAGE
@app.get("/driver-signup", response_class=HTMLResponse)
async def get_signup_form():
    return """
    <html>
        <head><title>Driver Signup</title><script src="https://cdn.tailwindcss.com"></script></head>
        <body class="bg-gray-100 p-10">
            <div class="max-w-md mx-auto bg-white p-8 rounded shadow">
                <h1 class="text-2xl font-bold mb-4">Join the Fleet 🚛</h1>
                <form action="/register-driver" method="post" class="space-y-4">
                    <input name="name" placeholder="Name" class="w-full p-2 border rounded" required>
                    <input name="phone" placeholder="Phone" class="w-full p-2 border rounded" required>
                    <select name="vehicle" class="w-full p-2 border rounded"><option value="pickup">Pickup Truck</option><option value="van">Van</option></select>
                    <button type="submit" class="w-full bg-blue-600 text-white p-2 rounded font-bold">Sign Up</button>
                </form>
            </div>
        </body>
    </html>
    """

# 3. ADMIN PANEL
@app.get("/admin", response_class=HTMLResponse)
async def get_admin_panel():
    # Fetch active jobs
    conn = sqlite3.connect('runner.db')
    c = conn.cursor()
    jobs = c.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
    conn.close()
    
    jobs_html = ""
    for j in jobs:
        jobs_html += f"<div class='bg-gray-700 p-4 mb-2 rounded border-l-4 border-green-400'><p class='font-bold'>{j[1]}</p><p class='text-sm'>{j[2]} -> {j[3]}</p><p class='text-green-400 font-mono'>${j[5]}</p></div>"

    return f"""
    <html>
        <head><script src="https://cdn.tailwindcss.com"></script></head>
        <body class="bg-gray-800 p-10 text-white">
            <div class="max-w-2xl mx-auto">
                <h1 class="text-3xl font-bold mb-6">Dispatcher Admin</h1>
                <div class="bg-gray-700 p-6 rounded shadow-lg mb-8">
                    <h2 class="text-xl mb-4">Live Jobs</h2>
                    {jobs_html}
                    <button onclick="location.reload()" class="mt-4 text-blue-400 text-sm">Refresh List</button>
                </div>
            </div>
        </body>
    </html>
    """

# ==========================================
#               API ENDPOINTS
# ==========================================

@app.post("/api/quote")
async def api_get_quote(req: QuoteRequest):
    pickup_coords = get_lat_long(req.pickup)
    dropoff_coords = get_lat_long(req.dropoff)
    
    if not pickup_coords or not dropoff_coords:
        # Fallback for testing if API fails
        pickup_coords = (49.2827, -123.1207)
        dropoff_coords = (49.7016, -123.1558)
    
    price = calculate_price(pickup_coords, dropoff_coords)
    return {"price": price}

@app.post("/api/book")
async def api_book_job(req: BookingRequest):
    conn = sqlite3.connect('runner.db')
    c = conn.cursor()
    c.execute("INSERT INTO jobs (description, pickup_addr, dropoff_addr, customer_phone, price, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
              (req.description, req.pickup, req.dropoff, req.phone, req.price, "OPEN", datetime.now().isoformat()))
    job_id = c.lastrowid
    conn.commit()
    conn.close()
    
    print(f"--- 🔔 NEW BOOKING: {req.description} (${req.price}) ---")
    
    return {"status": "booked", "job_id": job_id}

@app.post("/register-driver")
async def register_driver(name: str = Form(...), phone: str = Form(...), vehicle: str = Form(...)):
    conn = sqlite3.connect('runner.db')
    c = conn.cursor()
    c.execute("INSERT INTO drivers (name, phone, vehicle, status) VALUES (?, ?, ?, ?)", (name, phone, vehicle, "ACTIVE"))
    conn.commit()
    conn.close()
    return {"message": "Welcome!"}

if __name__ == "__main__":
    print("🚀 Sea to Sky Runner Live!")
    print("👉 Customer Site: http://127.0.0.1:8000/")
    print("👉 Admin Panel:   http://127.0.0.1:8000/admin")
    uvicorn.run(app, host="127.0.0.1", port=8000)