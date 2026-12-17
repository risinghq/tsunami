CREATE TABLE `release` (
	`revision` text PRIMARY KEY NOT NULL,
	`digest` text NOT NULL,
	`created_at` integer NOT NULL
);
--> statement-breakpoint
ALTER TABLE `simulation` ADD `check_of` text;--> statement-breakpoint
ALTER TABLE `simulation` ADD `verdict` text;--> statement-breakpoint
ALTER TABLE `worker` ADD `revision` text;--> statement-breakpoint
-- Only an admin could issue an approved code so far. Those workers become ours: no owner, so they
-- recompute lent machines' runs instead of being sampled themselves.
UPDATE `worker` SET `owner_id` = NULL WHERE `id` IN (SELECT `worker_id` FROM `enrollment` WHERE `approved` = 1 AND `worker_id` IS NOT NULL);