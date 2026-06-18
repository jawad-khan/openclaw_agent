#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
==> WhatsApp Cloud API setup

The WhatsApp channel is OFF until WHATSAPP_ENABLED=true and credentials are set.
Inbound messages CANNOT be polled — they arrive via webhook, so you run
`contactus serve` and point the Cloud API webhook at it.

1. Create a Meta app:  https://developers.facebook.com/apps  (Business type)
   Add the "WhatsApp" product. Note the test phone number + Phone number ID.

2. Get credentials:
     - Temporary or System-User access token  -> WHATSAPP_TOKEN
     - Phone number ID                         -> WHATSAPP_PHONE_NUMBER_ID
     - Pick any string as the verify token     -> WHATSAPP_VERIFY_TOKEN
     - (optional) App Secret for signatures    -> WHATSAPP_APP_SECRET

3. Set in .env:
     WHATSAPP_ENABLED=true
     WHATSAPP_TOKEN=...
     WHATSAPP_PHONE_NUMBER_ID=...
     WHATSAPP_VERIFY_TOKEN=my-verify-token
     WHATSAPP_APP_SECRET=...            # optional
     WHATSAPP_REVIEW_RECIPIENT=15551234567   # your number (wa_id) for draft pings

4. Install serve deps and run the webhook:
     pip install -e ".[serve]"
     contactus serve --port 8080

5. Expose it publicly (dev) and register the webhook:
     cloudflared tunnel --url http://localhost:8080      # or ngrok http 8080
   In the Meta app -> WhatsApp -> Configuration -> Webhook:
     Callback URL:  https://<public-host>/webhook/whatsapp
     Verify token:  <WHATSAPP_VERIFY_TOKEN>
   Subscribe to the "messages" field.

6. Send a WhatsApp message to your number, then:
     contactus drafts list
     contactus drafts send <draft_id>

Replies are held in data/drafts/whatsapp/ and never auto-sent.
EOF
