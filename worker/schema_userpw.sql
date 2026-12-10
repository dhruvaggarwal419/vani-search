-- passwords for email users (set after the first email-code confirmation)
ALTER TABLE users ADD COLUMN pw_salt TEXT;
ALTER TABLE users ADD COLUMN pw_hash TEXT;
