-- Add WhatsApp agent columns to existing leads table (production migration).
-- Run once against the existing contact_leads.db before deploying the agent.
ALTER TABLE leads ADD COLUMN source TEXT DEFAULT 'website';
ALTER TABLE leads ADD COLUMN whatsapp_phone TEXT;
ALTER TABLE leads ADD COLUMN qualification_status TEXT DEFAULT 'pending';
ALTER TABLE leads ADD COLUMN company_size TEXT;
ALTER TABLE leads ADD COLUMN requires_human BOOLEAN DEFAULT 0;
ALTER TABLE leads ADD COLUMN first_contact_at TIMESTAMP;

-- conversations and messages tables are created automatically by init_schema()
-- on first boot of the new code, so no migration needed for them.
