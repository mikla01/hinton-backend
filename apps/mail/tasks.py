from celery import shared_task

from .models import MailboxConnection
from .scanner import scan_mailbox


@shared_task
def scan_mailbox_task(mailbox_id: int) -> dict:
    mb = MailboxConnection.objects.select_related("user").filter(pk=mailbox_id, active=True).first()
    if not mb:
        return {"skipped": True}
    return scan_mailbox(mb)


@shared_task
def scan_all_mailboxes() -> dict:
    total = 0
    for mb in MailboxConnection.objects.select_related("user").filter(active=True):
        scan_mailbox(mb)
        total += 1
    return {"mailboxes_scanned": total}
