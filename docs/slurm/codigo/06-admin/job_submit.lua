-- job_submit.lua — se ejecuta en slurmctld al enviar o modificar un trabajo.
-- Permite revisar, completar o rechazar la petición antes de aceptarla.
-- Colocar en el directorio de configuración (junto a slurm.conf) y activar con
--   JobSubmitPlugins=lua
-- Se recarga en cada envío: un error de sintaxis deja la última versión válida.

function slurm_job_submit(job_desc, part_list, submit_uid)

    -- 1) Obligar a declarar el tiempo: sin él, el backfill trabaja a ciegas.
    if job_desc.time_limit == slurm.NO_VAL then
        slurm.log_user("Indica un tiempo límite con --time (p. ej. --time=02:00:00)")
        return slurm.ESLURM_INVALID_TIME_LIMIT
    end

    -- 2) Nombre por defecto más útil que "wrap" o el nombre del script.
    if job_desc.name == nil or job_desc.name == "" then
        job_desc.name = "trabajo_" .. tostring(submit_uid)
    end

    -- 3) Encaminar automáticamente a la partición de GPU.
    local pide_gpu = (job_desc.tres_per_job and job_desc.tres_per_job:find("gpu"))
                  or (job_desc.tres_per_node and job_desc.tres_per_node:find("gpu"))
    if pide_gpu and (job_desc.partition == nil or job_desc.partition == "") then
        job_desc.partition = "gpu"
        slurm.log_user("Trabajo con GPU: enviado a la partición 'gpu'")
    end

    -- 4) Impedir que un trabajo de GPU ocupe una GPU sin usarla.
    if pide_gpu and job_desc.min_cpus ~= slurm.NO_VAL and job_desc.min_cpus > 32 then
        slurm.log_user("Máximo 32 CPU por trabajo en la partición de GPU")
        return slurm.ESLURM_INVALID_CPU_COUNT
    end

    -- 5) Dejar traza en el registro del controlador.
    slurm.log_info("job_submit: uid=%u particion=%s nombre=%s",
                   submit_uid, tostring(job_desc.partition), tostring(job_desc.name))

    return slurm.SUCCESS
end

function slurm_job_modify(job_desc, job_ptr, part_list, modify_uid)
    return slurm.SUCCESS
end

return slurm.SUCCESS
