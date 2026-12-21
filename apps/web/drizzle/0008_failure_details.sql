-- Failed runs before this migration carry one English line for every cause. A lapsed job has its
-- own error; every other failed job is read as a program error.
UPDATE `job` SET `details` = 'El equipo que hacía el cálculo dejó de responder. Intente de nuevo en unos minutos.'
WHERE `status` = 'failed' AND `error` = 'Simulation stopped without reporting a result';--> statement-breakpoint
UPDATE `job` SET `details` = 'Un error del programa detuvo el cálculo. Si lo repite con los mismos datos, lo más probable es que vuelva a fallar.'
WHERE `status` = 'failed' AND `error` LIKE 'Simulation failed%';--> statement-breakpoint
UPDATE `simulation` SET `details` = (
  SELECT `details` FROM `job`
  WHERE `job`.`simulation_id` = `simulation`.`id` AND `job`.`status` = 'failed' AND `job`.`error` IS NOT NULL
  ORDER BY `job`.`finished_at` LIMIT 1
)
WHERE `status` = 'failed';
