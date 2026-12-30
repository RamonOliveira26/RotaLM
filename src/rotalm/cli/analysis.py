from argparse import Namespace
import json
from rotalm.core.analysis import summarize, compare
from rotalm.core.errors import DomainError
from rotalm.model.registry import state_root
from rotalm.storage.catalog import Catalog
from rotalm.worker.queue import Queue


def command(args: Namespace) -> int:
    try:
        db = Catalog(state_root().parent)
        if args.command == "cancel":
            queue = Queue(db)
            queue.cancel(args.id)
            print(json.dumps(dict(run_id=args.id, status=queue.state(args.id))))
        else:
            print(
                compare(
                    summarize(db, args.left),
                    summarize(db, args.right),
                    args.exploratory,
                ).model_dump_json()
            )
        return 0
    except DomainError as e:
        print(json.dumps(e.public()))
        return e.status
