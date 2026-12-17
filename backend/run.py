"""Development entry point.

Run the API with:
    python run.py
The Flask CLI (for migrations and the create-admin command) also uses this file
through FLASK_APP.

The development port is always 5000, which the Vite proxy expects. A hosting
platform may set PORT; that value is used only in production.
"""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    port = 5000
    configured = os.environ.get("PORT")
    if configured and app.config.get("ENV_NAME") == "production":
        port = int(configured)

    # host 127.0.0.1 keeps the development server off the network.
    app.run(host="127.0.0.1", port=port, debug=app.config.get("DEBUG", False))
