ALTER TABLE `simulation` ADD `visibility` text DEFAULT 'private' NOT NULL;--> statement-breakpoint
CREATE INDEX `simulation_visibility_finished_at_idx` ON `simulation` (`visibility`,`finished_at`);