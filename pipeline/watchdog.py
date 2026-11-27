"""Exécution parallèle avec délai maximal par élément : une requête bloquée (réseau, limite Yahoo) est abandonnée
au lieu de figer toute la mise à jour automatique. Les fils abandonnés sont des démons et n'empêchent pas la fin du programme."""
import threading, queue, time

def run_bounded(func, items, workers=4, timeout=300, on_timeout=None):
    """Applique func à chaque élément avec au plus `workers` appels simultanés ; renvoie les résultats au fil de l'eau
    (ordre d'achèvement). Un appel qui dépasse `timeout` secondes est abandonné : on_timeout(item) fournit le résultat de remplacement."""
    q = queue.Queue(); pending = list(items); active = {}; seq = 0
    def work(i, x):
        try: q.put((i, func(x), None))
        except Exception as e: q.put((i, None, e))
    while pending or active:
        while pending and len(active) < workers:
            x = pending.pop(0); seq += 1
            threading.Thread(target=work, args=(seq, x), daemon=True).start(); active[seq] = (x, time.time())
        try:
            i, r, e = q.get(timeout=2)
            if i in active:  # un résultat tardif d'un appel déjà abandonné est ignoré
                x, _ = active.pop(i)
                yield r if e is None else (on_timeout(x) if on_timeout else None)
        except queue.Empty:
            pass
        now = time.time()
        for i, (x, t0) in list(active.items()):
            if now - t0 > timeout:
                active.pop(i)
                yield on_timeout(x) if on_timeout else None
