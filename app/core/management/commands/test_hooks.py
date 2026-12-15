# trace: NFR-OM-06
"""``python manage.py test_hooks`` - set ENV-01 test states (NFR-OM-06). Refused unless test hooks are enabled,
which settings forbid in production.

Examples:
  python manage.py test_hooks --now 2027-04-30T23:59:59.900+09:00
  python manage.py test_hooks --payment-delay 11
  python manage.py test_hooks --payment-fault connection_error
  python manage.py test_hooks --fail-order-confirmation
  python manage.py test_hooks --clear
"""

import json

from django.core.management.base import BaseCommand, CommandError

from core import testhooks


class Command(BaseCommand):
    help = "ENV-01 test hooks (current time, mock payment delay/faults, order confirmation fault)."

    def add_arguments(self, parser):
        parser.add_argument("--now", dest="fixed_now")
        parser.add_argument("--real-time", action="store_true", help="remove the fixed current time")
        parser.add_argument("--payment-delay", type=float, dest="payment_delay_seconds")
        parser.add_argument("--payment-fault", choices=testhooks.PAYMENT_FAULTS)
        parser.add_argument("--no-payment-fault", action="store_true")
        parser.add_argument("--fail-order-confirmation", action="store_true")
        parser.add_argument("--no-fail-order-confirmation", action="store_true")
        parser.add_argument("--clear", action="store_true")
        parser.add_argument("--show", action="store_true")

    def handle(self, *args, **options):
        if not testhooks.enabled():
            raise CommandError("Test hooks are disabled (set MINICOMMERCE_TEST_HOOKS_ENABLED=true in ENV-01).")
        try:
            if options["clear"]:
                testhooks.clear()
            values = {}
            if options["fixed_now"]:
                values["fixed_now"] = options["fixed_now"]
            if options["real_time"]:
                values["fixed_now"] = None
            if options["payment_delay_seconds"] is not None:
                values["payment_delay_seconds"] = options["payment_delay_seconds"] or None
            if options["payment_fault"]:
                values["payment_fault"] = options["payment_fault"]
            if options["no_payment_fault"]:
                values["payment_fault"] = None
            if options["fail_order_confirmation"]:
                values["fail_order_confirmation"] = True
            if options["no_fail_order_confirmation"]:
                values["fail_order_confirmation"] = None
            if values:
                testhooks.set_state(**values)
        except (RuntimeError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(testhooks.get_state(), ensure_ascii=False))
