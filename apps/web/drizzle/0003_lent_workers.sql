ALTER TABLE `enrollment` ADD `created_by` text REFERENCES user(id) ON DELETE cascade;--> statement-breakpoint
ALTER TABLE `enrollment` ADD `approved` integer DEFAULT false NOT NULL;--> statement-breakpoint
ALTER TABLE `worker` ADD `owner_id` text REFERENCES user(id) ON DELETE set null;--> statement-breakpoint
ALTER TABLE `worker` ADD `approved_at` integer;--> statement-breakpoint
-- Every code and worker before this migration came from an admin.
UPDATE `enrollment` SET `approved` = true;--> statement-breakpoint
UPDATE `worker` SET `approved_at` = `created_at`;
