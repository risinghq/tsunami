CREATE TABLE `job` (
	`id` text PRIMARY KEY NOT NULL,
	`simulation_id` text NOT NULL,
	`kind` text NOT NULL,
	`status` text DEFAULT 'queued' NOT NULL,
	`details` text,
	`step` text,
	`step_index` integer,
	`total_steps` integer,
	`step_fraction` real,
	`error` text,
	`attempt` integer DEFAULT 0 NOT NULL,
	`available_at` integer,
	`lease_token` text,
	`lease_expires_at` integer,
	`worker_id` text,
	`created_at` integer NOT NULL,
	`started_at` integer,
	`finished_at` integer,
	FOREIGN KEY (`simulation_id`) REFERENCES `simulation`(`id`) ON UPDATE no action ON DELETE cascade
);
--> statement-breakpoint
CREATE INDEX `job_status_available_at_idx` ON `job` (`status`,`available_at`);--> statement-breakpoint
CREATE INDEX `job_simulation_id_idx` ON `job` (`simulation_id`);--> statement-breakpoint
-- A wave job refuses flood outputs, so a worker that holds a flooding run across the deploy
-- could not finish it. Such a run goes back to the queue: the worker's next beat gets 409.
UPDATE `simulation` SET `status` = 'queued', `step` = NULL, `step_index` = NULL, `total_steps` = NULL, `step_fraction` = NULL, `available_at` = `created_at`, `lease_token` = NULL, `lease_expires_at` = NULL, `worker_id` = NULL, `started_at` = NULL
WHERE `status` = 'running' AND json_extract(`params`, '$.flood') IS NOT NULL;--> statement-breakpoint
-- Every run's queue state becomes its wave job, under the run's id, so a worker that holds a
-- lease across the deploy still reports to the same id.
INSERT INTO `job` (`id`, `simulation_id`, `kind`, `status`, `details`, `step`, `step_index`, `total_steps`, `step_fraction`, `error`, `attempt`, `available_at`, `lease_token`, `lease_expires_at`, `worker_id`, `created_at`, `started_at`, `finished_at`)
SELECT `id`, `id`, 'wave', `status`, `details`, `step`, `step_index`, `total_steps`, `step_fraction`, `error`, `attempt`, `available_at`, `lease_token`, `lease_expires_at`, `worker_id`, `created_at`, `started_at`, `finished_at` FROM `simulation`;--> statement-breakpoint
-- A queued run that floods a coast gets its flood job.
INSERT INTO `job` (`id`, `simulation_id`, `kind`, `status`, `details`, `available_at`, `created_at`)
SELECT lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' || substr(hex(randomblob(2)), 2) || '-a' || substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6))), `id`, 'flood', 'queued', `details`, `created_at`, `created_at`
FROM `simulation` WHERE `status` = 'queued' AND json_extract(`params`, '$.flood') IS NOT NULL;--> statement-breakpoint
DROP INDEX `simulation_status_available_at_idx`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `step`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `step_index`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `total_steps`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `step_fraction`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `attempt`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `available_at`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `lease_token`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `lease_expires_at`;--> statement-breakpoint
ALTER TABLE `simulation` DROP COLUMN `worker_id`;