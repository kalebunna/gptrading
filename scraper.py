import requests
from bs4 import BeautifulSoup
from datetime import datetime
import pandas as pd

def scrape_forex_factory():
    """
    Scrapes today's HIGH-impact USD news from ForexFactory.
    Includes Actual, Forecast, and Previous values.
    """
    # Filter for today and USD to keep it focused
    url = "https://www.forexfactory.com/calendar?day=today"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            return "Could not retrieve news from ForexFactory."
        
        soup = BeautifulSoup(response.content, 'html.parser')
        table = soup.find('table', class_='calendar__table')
        
        if not table:
            return "No news table found on ForexFactory."
        
        news_items = []
        rows = table.find_all('tr', class_='calendar__row')
        
        for row in rows:
            # Currency Check
            curr_td = row.find('td', class_='calendar__currency')
            if not curr_td or curr_td.text.strip() != "USD":
                continue

            # Impact (High Impact is red icon)
            impact_td = row.find('td', class_='calendar__impact')
            impact_span = impact_td.find('span') if impact_td else None
            if not impact_span or 'icon--ff-impact-red' not in impact_span.get('class', []):
                continue
            
            # Event name
            event = row.find('td', class_='calendar__event').text.strip()
            
            # Time
            time_td = row.find('td', class_='calendar__time')
            time_val = time_td.text.strip() if time_td else "All Day"

            # Values
            actual = row.find('td', class_='calendar__actual').text.strip()
            forecast = row.find('td', class_='calendar__forecast').text.strip()
            previous = row.find('td', class_='calendar__previous').text.strip()
            
            news_items.append(
                f"🕒 {time_val} | 🚩 HIGH | {event}\n"
                f"   Actual: {actual if actual else '---'} | Forecast: {forecast if forecast else '---'} | Prev: {previous if previous else '---'}"
            )
        
        if not news_items:
            return "No high-impact USD news for today."
            
        return "\n\n".join(news_items)
        
    except Exception as e:
        return f"Error scraping news: {str(e)}"

if __name__ == "__main__":
    print(scrape_forex_factory())
