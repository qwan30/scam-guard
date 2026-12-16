# Offline lineage and correction index

Keep SQLite in a private service directory. Bind Index to an authorized tenant UUID. Resolve the snapshot and report digest through Registry.resolve immediately before ingest. Never derive that digest from untrusted batch input. The registry and correction index are separate authorities and neither replaces Core posting controls.

Ingestion atomically loads source:<raw transfer digest>:<line> to row:<release digest>:<intent UUID> from a verified copy of origin.sqlite. Replays preserve revocations. Event references must include immutable producer identity and revision. Register an event with event(), then use derive(child, parents) with complete, versioned dependency sets. Bound fan-in to 4096. Split larger training sets into separately registered dataset shards referenced by the model. Use opaque references only.

Use trace(ref, upstream=True) for provenance and trace(ref) for downstream impacts. Both count traversed edges, raising OverflowError instead of returning partial results. Pass an already approved correction ticket ID to revoke. Repeatedly call advance until it returns True. Each transaction scans one parent and at most limit plus one children. Pending work survives restart and blocks require_current and new derivations for that tenant. History remains queryable. A revoked reference is permanently invalid. Rebuild under fresh identities.

This component neither dispatches external invalidations nor authorizes online decisions. Integrators must enforce access to the database and coordinate registry withdrawal, authority epochs and downstream correction delivery.
