# Kachi Care Solutions — Full-Stack Web Application

A full-stack **Python Flask + SQLite + HTML/CSS/JavaScript** web platform built for **Kachi Care Solutions**.

## Key Features Included
1. **Custom Homepage (`templates/index.html`)**:
   - Uses the Kachi Care Solutions homepage layout with services, 3-month Healthcare Assistant & Caregiver Training curriculum, community outreach, team profiles, newsletter subscription form, approved testimonials preview, and latest admin-published events.
2. **Events-Only Admin Publishing (`/admin/events` & `/events`)**:
   - No dummy programs are seeded; admins publish upcoming or past events with full details and multiple photos and videos rendered via an interactive **Carousel** and **Picture-in-Picture (PiP)** preview.
3. **Moderated Testimonials (`/testimonials` & `/admin/testimonials`)**:
   - Visitors submit reviews that remain hidden until approved by an admin; approving publishes the review and sends an email confirmation.
4. **Newsletter Subscription & Rich Broadcast Studio (`/#newsletter` & `/admin/newsletter`)**:
   - Visitors subscribe from the homepage; admins send rich HTML newsletters with images, video links, and call-to-action links.
5. **Contact Us & Direct Admin Dashboard Reply (`/contact` & `/admin/messages`)**:
   - Visitors log inquiries on `/contact`, and admins reply directly from the dashboard to send a branded email straight to the user's inbox.
6. **Direct Automated Email Messaging & Audit Log (`/admin/email-logs`)**:
   - Every action triggers a styled HTML email and logs delivery status in SQLite.

## Quick Setup & Run
```bash
cd kachicaresolutions_webapp
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your SMTP email credentials and live Paystack keys
python app.py
```

- **Public Website:** `http://127.0.0.1:5000/`
- **Admin Login Portal:** `http://127.0.0.1:5000/admin-access/kachi-portal-access`
  - **Default Email:** `kachisolutions@gmail.com`
  - **Default Password:** `Admin@Kachi2026`
