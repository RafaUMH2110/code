# Chuleta de peticiones de GPU

| Objetivo | Opciones |
|---|---|
| 1 GPU para todo el trabajo | `--gpus=1` |
| 2 GPU en cada nodo | `--gpus-per-node=2` |
| 1 GPU por tarea (4 tareas) | `--ntasks=4 --gpus-per-task=1` |
| Un modelo concreto | `--gpus=a100:2` o `--gres=gpu:a100:2` |
| CPU y memoria proporcionales | `--cpus-per-gpu=8 --mem-per-gpu=32G` |
| GPU conectadas entre sí (NVLink) | `--gres-flags=enforce-binding` |
| Fijar cada tarea a una GPU | `--gpu-bind=single:1` |
| Fracción de GPU (si hay sharding) | `--gres=shard:25` |

Comprobaciones dentro del trabajo:

```bash
echo $SLURM_JOB_GPUS          # GPU del trabajo en este nodo
echo $CUDA_VISIBLE_DEVICES    # numeración que ve el proceso (empieza en 0)
nvidia-smi topo -m            # topología NVLink/PCIe entre las GPU visibles
```

Todas las opciones `--gpu*` requieren `SelectType=select/cons_tres`.
