# eBay tracker

Checks eBay about every 5 minutes and pushes new matching listings to your phone.
As a backup, it also opens a GitHub issue for each match, which GitHub emails to you.

## Setup
1. **eBay keys:** sign up at https://developer.ebay.com and create a *Production* keyset.
   eBay asks you to handle "marketplace account deletion" notices before the keys work;
   this script stores no user data (only listing IDs), so look at the exemption option.
2. **Phone alerts:** install the free **ntfy** app and subscribe to a long, hard-to-guess
   topic name. Anyone who knows the name can read it.
3. **GitHub:** create a public repository and upload these files, keeping the
   `.github/workflows/tracker.yml` path. That folder is hidden on many computers.
4. In the repository, go to Settings > Secrets and variables > Actions and add
   `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET` and `NTFY_TOPIC`.
5. Edit `config.json`, then go to Actions > eBay tracker > Run workflow to test.

## config.json
| Setting | Meaning |
|---|---|
| keywords | What you would type into eBay search; (a, b) means either |
| category_id | eBay category (139971 is Video Game Consoles) |
| item_location_country | Where the item ships from, e.g. US |
| condition_ids | 1000 new, 1500 open box, 2000 certified refurbished, 3000 used, 7000 for parts |
| min_price / max_price | Item price (auctions: see note below) |
| max_total | Price plus shipping, when shipping is known |
| buying_options | FIXED_PRICE, AUCTION, BEST_OFFER |
| must_include / exclude | Words the title must or must not contain (plain text match) |
| min_seller_feedback | Lowest seller feedback percentage |

Add more objects to `watches` to track more products.

## Notes
- Backup emails go to the address in your GitHub notification settings. The issues are
  public in a public repository. You can close or ignore them.
- To test both alerts, go to Actions > eBay tracker > Run workflow and tick
  "Only send a test alert".
- Only listings created after the first run are sent. The first run sends one
  "tracking started" message. To start over for a watch, change its name.
- An auction is alerted once, at its current bid, which can rise later.
- GitHub can start scheduled runs late or skip one. Running every 5 minutes is only
  free in a public repository. In a private one, use `7,37 * * * *` (every 30 minutes),
  which is around 1,500 Actions minutes a month.
- Never put your eBay keys or ntfy topic in a file. Keep them in the repository's secrets.
