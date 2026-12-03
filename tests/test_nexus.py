from datetime import datetime, timezone
from support_agent import SupportTicketAgent
from support_agent.nexus import NexusStore, risk_assessment, frustration_index, generate_synthetic


def test_nexus_sidecar_preserves_original_ticket_schema(tmp_path):
    db=tmp_path/'tickets.db'; agent=SupportTicketAgent(db_path=str(db)); store=NexusStore(str(db))
    ticket=agent.process({'customer_name':'A','customer_email':'a@example.com','customer_tier':'Standard','channel':'Email','message':'I cannot log in to my account.'})
    before=agent.get_ticket(ticket['ticket_id'])
    store.review(ticket['ticket_id'],'reviewer','confirmed','Checked and accepted')
    after=agent.get_ticket(ticket['ticket_id'])
    assert before == after
    assert store.latest_reviews()[0]['ticket_id'] == ticket['ticket_id']
    assert store.audit()[0]['action'] == 'confirmed'


def test_risk_and_frustration_are_explainable_heuristics(tmp_path):
    agent=SupportTicketAgent(db_path=str(tmp_path/'db.sqlite')); store=NexusStore(agent.db.path)
    t=agent.process({'customer_name':'A','customer_email':'a@example.com','customer_tier':'VIP','channel':'Email','message':'This is terrible and I cannot access my account.'})
    rows=agent.list_tickets(); risk=risk_assessment(t,rows); frustration=frustration_index(t,rows)
    assert 0 <= risk['score'] <= 100
    assert risk['factors'] and 'not a calibrated probability' in risk['method']
    assert 0 <= frustration['score'] <= 100


def test_synthetic_batch_is_tagged_and_batch_removal_is_scoped(tmp_path):
    agent=SupportTicketAgent(db_path=str(tmp_path/'db.sqlite')); store=NexusStore(agent.db.path)
    real=agent.process({'customer_name':'Real','customer_email':'real@example.com','customer_tier':'Standard','channel':'Email','message':'Please help me with my order status.'})
    batch, ids=generate_synthetic(agent,store,count=30,days=7)
    assert len(ids) > 0
    assert all(store.metadata()[tid]['batch_id']==batch for tid in ids)
    deleted=store.remove_batch(agent,batch)
    assert deleted==len(ids)
    assert agent.get_ticket(real['ticket_id']) is not None
    assert all(agent.get_ticket(tid) is None for tid in ids)
