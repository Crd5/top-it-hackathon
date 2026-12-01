-- Модель v1, критерий №5 Чекпоинта 1. UTF-8. Идентификаторы внутренние, TEXT.
-- Время: ISO 8601 с +03:00; демо только Europe/Moscow. Интервалы [начало, конец).
PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE support_group (
 id TEXT NOT NULL PRIMARY KEY, name TEXT NOT NULL UNIQUE
);
CREATE TABLE employee (
 id TEXT NOT NULL PRIMARY KEY, display_name TEXT NOT NULL, group_id TEXT NOT NULL REFERENCES support_group(id),
 UNIQUE(id,group_id)
);
CREATE TABLE tariff (id TEXT NOT NULL PRIMARY KEY, name TEXT NOT NULL UNIQUE CHECK(name IN ('Базовый','Бизнес+','Сети')));
CREATE TABLE queue (
 id TEXT NOT NULL PRIMARY KEY, name TEXT NOT NULL UNIQUE, group_id TEXT NOT NULL REFERENCES support_group(id),
 tariff_id TEXT REFERENCES tariff(id), clarification INTEGER NOT NULL DEFAULT 0 CHECK(clarification IN (0,1)),
 CHECK((clarification=1 AND tariff_id IS NULL) OR (clarification=0 AND tariff_id IS NOT NULL)),
 UNIQUE(group_id,tariff_id), UNIQUE(id,group_id)
);
CREATE TABLE client (
 id TEXT NOT NULL PRIMARY KEY, external_id TEXT, inn TEXT, name TEXT NOT NULL,
 source TEXT NOT NULL, quality_owner_id TEXT NOT NULL REFERENCES employee(id)
);
CREATE TABLE contact (
 id TEXT NOT NULL PRIMARY KEY, client_id TEXT NOT NULL REFERENCES client(id), name TEXT, channel_address TEXT,
 CHECK(name IS NOT NULL OR channel_address IS NOT NULL), UNIQUE(id,client_id)
);
CREATE TABLE point (
 id TEXT NOT NULL PRIMARY KEY, client_id TEXT NOT NULL REFERENCES client(id), external_id TEXT,
 label TEXT NOT NULL, timezone TEXT NOT NULL DEFAULT 'Europe/Moscow', UNIQUE(id,client_id)
);
CREATE TABLE terminal (
 id TEXT NOT NULL PRIMARY KEY, serial_raw TEXT, temporary_id TEXT, source TEXT NOT NULL,
 model TEXT, software_version TEXT, CHECK(serial_raw IS NOT NULL OR temporary_id IS NOT NULL)
);
CREATE TABLE deployment (
 id TEXT NOT NULL PRIMARY KEY, terminal_id TEXT NOT NULL REFERENCES terminal(id), point_id TEXT NOT NULL REFERENCES point(id),
 valid_from TEXT NOT NULL, valid_to TEXT, confirmed INTEGER NOT NULL CHECK(confirmed IN (0,1)), evidence TEXT NOT NULL,
 CHECK(julianday(valid_from) IS NOT NULL), CHECK(valid_to IS NULL OR julianday(valid_to)>julianday(valid_from))
);
CREATE TABLE contract (
 id TEXT NOT NULL PRIMARY KEY, client_id TEXT NOT NULL REFERENCES client(id), number TEXT NOT NULL, version TEXT NOT NULL,
 valid_from TEXT NOT NULL, valid_to TEXT, terms_status TEXT NOT NULL CHECK(terms_status IN ('Подтверждено','Требует подтверждения')),
 compensation_terms TEXT NOT NULL, UNIQUE(number,version), UNIQUE(id,client_id),
 CHECK(julianday(valid_from) IS NOT NULL), CHECK(valid_to IS NULL OR julianday(valid_to)>julianday(valid_from))
);
CREATE TABLE coverage (
 id TEXT NOT NULL PRIMARY KEY, contract_id TEXT NOT NULL, client_id TEXT NOT NULL, point_id TEXT NOT NULL,
 tariff_id TEXT NOT NULL REFERENCES tariff(id), valid_from TEXT NOT NULL, valid_to TEXT,
 policy_version TEXT NOT NULL, evidence TEXT NOT NULL,
 FOREIGN KEY(contract_id,client_id) REFERENCES contract(id,client_id),
 FOREIGN KEY(point_id,client_id) REFERENCES point(id,client_id), UNIQUE(id,point_id),
 CHECK(julianday(valid_from) IS NOT NULL), CHECK(valid_to IS NULL OR julianday(valid_to)>julianday(valid_from))
);
CREATE TABLE service (
 id TEXT NOT NULL PRIMARY KEY CHECK(id IN ('S01','S02','S03','S04','S05','S06','S07','S08','S09','S10')),
 name TEXT NOT NULL, owner_group_id TEXT NOT NULL REFERENCES support_group(id),
 base_priority TEXT NOT NULL CHECK(base_priority IN ('Критический','Высокий','Обычный','Низкий')),
 result_rule TEXT NOT NULL
);
CREATE TABLE incident (
 id TEXT NOT NULL PRIMARY KEY, service_id TEXT REFERENCES service(id), detected_at TEXT NOT NULL,
 symptom TEXT NOT NULL, owner_id TEXT NOT NULL REFERENCES employee(id),
 status TEXT NOT NULL CHECK(status IN ('Гипотеза','Подтверждён','Восстановлен')), evidence TEXT NOT NULL,
 restored_at TEXT
);
CREATE TABLE request (
 id TEXT NOT NULL PRIMARY KEY, client_id TEXT REFERENCES client(id), point_id TEXT, contact_id TEXT,
 service_id TEXT REFERENCES service(id), incident_id TEXT REFERENCES incident(id), coverage_id TEXT,
 first_contact_at TEXT NOT NULL, registered_at TEXT NOT NULL, channel TEXT NOT NULL,
 description TEXT NOT NULL CHECK(length(trim(description))>0),
 priority TEXT NOT NULL CHECK(priority IN ('Критический','Высокий','Обычный','Низкий')),
 priority_reason TEXT NOT NULL, incomplete_reason TEXT,
 queue_id TEXT NOT NULL, group_id TEXT NOT NULL, owner_id TEXT NOT NULL REFERENCES employee(id),
 status TEXT NOT NULL CHECK(status IN ('Новое','Классификация','В работе','Ожидает клиента','Ожидает внешнюю сторону','Решено','Закрыто','Переоткрыто','Отменено')),
 result_text TEXT, result_evidence TEXT, result_at TEXT,
 FOREIGN KEY(point_id,client_id) REFERENCES point(id,client_id),
 FOREIGN KEY(contact_id,client_id) REFERENCES contact(id,client_id),
 FOREIGN KEY(coverage_id,point_id) REFERENCES coverage(id,point_id),
 FOREIGN KEY(queue_id,group_id) REFERENCES queue(id,group_id),
 CHECK((point_id IS NULL AND contact_id IS NULL) OR client_id IS NOT NULL),
 CHECK(coverage_id IS NULL OR point_id IS NOT NULL),
 CHECK(julianday(first_contact_at) IS NOT NULL AND julianday(registered_at)>=julianday(first_contact_at)),
 CHECK(result_at IS NULL OR julianday(result_at)>=julianday(first_contact_at)),
 CHECK(status NOT IN ('Решено','Закрыто') OR
       (service_id IS NOT NULL AND result_text IS NOT NULL AND result_evidence IS NOT NULL AND result_at IS NOT NULL)),
 CHECK((client_id IS NOT NULL AND point_id IS NOT NULL AND service_id IS NOT NULL) OR incomplete_reason IS NOT NULL)
);
CREATE TABLE assignment (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id),
 from_owner_id TEXT NOT NULL REFERENCES employee(id), to_owner_id TEXT NOT NULL REFERENCES employee(id),
 to_queue_id TEXT NOT NULL REFERENCES queue(id), offered_at TEXT NOT NULL,
 actor_id TEXT NOT NULL REFERENCES employee(id), reason TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('Предложено','Принято','Отказ','Тайм-аут')),
 decided_at TEXT, accepted_by TEXT REFERENCES employee(id), applied_at TEXT,
 CHECK(status<>'Принято' OR (accepted_by IS NOT NULL AND accepted_by=to_owner_id AND decided_at IS NOT NULL)),
 CHECK(decided_at IS NULL OR julianday(decided_at)>=julianday(offered_at))
);
CREATE TABLE interaction (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), occurred_at TEXT NOT NULL,
 channel TEXT NOT NULL, kind TEXT NOT NULL, direction TEXT NOT NULL CHECK(direction IN ('Входящее','Исходящее','Внутреннее')),
 author TEXT NOT NULL, content TEXT NOT NULL, visibility TEXT NOT NULL CHECK(visibility IN ('Внутренняя','Клиенту')),
 external_event_id TEXT, UNIQUE(id,request_id), CHECK(julianday(occurred_at) IS NOT NULL)
);
CREATE TABLE source_record (
 id TEXT NOT NULL PRIMARY KEY, source_file TEXT NOT NULL, sheet TEXT NOT NULL, source_row TEXT NOT NULL,
 raw_id TEXT, normalized_id TEXT, raw_timestamp TEXT NOT NULL, parsed_timestamp TEXT,
 timezone_assumption TEXT NOT NULL, match_status TEXT NOT NULL CHECK(match_status IN ('Не связан','Кандидат','Подтверждён','Конфликт')),
 request_id TEXT REFERENCES request(id), interaction_id TEXT, match_evidence TEXT NOT NULL, duplicate_group TEXT,
 FOREIGN KEY(interaction_id,request_id) REFERENCES interaction(id,request_id),
 CHECK(interaction_id IS NULL OR request_id IS NOT NULL),
 CHECK((match_status='Подтверждён' AND request_id IS NOT NULL) OR (match_status<>'Подтверждён' AND request_id IS NULL)),
 UNIQUE(source_file,sheet,source_row)
);
CREATE TABLE request_link (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), related_request_id TEXT NOT NULL REFERENCES request(id),
 kind TEXT NOT NULL, evidence TEXT NOT NULL, actor_id TEXT NOT NULL REFERENCES employee(id),
 CHECK(request_id<>related_request_id), UNIQUE(request_id,related_request_id,kind)
);
CREATE TABLE request_terminal (
 request_id TEXT NOT NULL REFERENCES request(id), terminal_id TEXT NOT NULL REFERENCES terminal(id),
 role TEXT NOT NULL CHECK(role IN ('Затронутый','Заменённый','Подменный')), evidence TEXT NOT NULL,
 PRIMARY KEY(request_id,terminal_id)
);
CREATE TABLE repair_task (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), terminal_id TEXT NOT NULL REFERENCES terminal(id),
 service_id TEXT NOT NULL DEFAULT 'S07' REFERENCES service(id) CHECK(service_id='S07'),
 owner_id TEXT NOT NULL REFERENCES employee(id), reason TEXT NOT NULL, due_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('Новое','В работе','Завершено')), result TEXT
);
CREATE TABLE visit (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), repair_id TEXT REFERENCES repair_task(id),
 assignee_id TEXT NOT NULL REFERENCES employee(id), planned_at TEXT NOT NULL, actual_at TEXT,
 status TEXT NOT NULL CHECK(status IN ('Назначен','Выполнен','Отменён')), evidence TEXT
);
CREATE TABLE article (
 id TEXT NOT NULL PRIMARY KEY, title TEXT NOT NULL, version TEXT NOT NULL, owner_id TEXT NOT NULL REFERENCES employee(id),
 status TEXT NOT NULL CHECK(status IN ('Черновик','Опубликована','Архив')), visibility TEXT NOT NULL CHECK(visibility IN ('Внутренняя','Портал')),
 reviewed_at TEXT NOT NULL, review_due TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(id,version)
);
CREATE TABLE service_article (
 service_id TEXT NOT NULL REFERENCES service(id), article_id TEXT NOT NULL REFERENCES article(id), PRIMARY KEY(service_id,article_id)
);
CREATE TABLE article_use (
 request_id TEXT NOT NULL REFERENCES request(id), article_id TEXT NOT NULL REFERENCES article(id),
 used_at TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(request_id,article_id,used_at)
);
-- Один ряд — одно обязательство. Защитный контроль хранится отдельно от договорного.
CREATE TABLE sla_clock (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id),
 kind TEXT NOT NULL CHECK(kind IN ('Реакция','Решение','Принятие эскалации')),
 scope TEXT NOT NULL CHECK(scope IN ('Договорный','Защитный','Операционный')),
 coverage_id TEXT REFERENCES coverage(id), tariff_snapshot TEXT NOT NULL,
 priority_snapshot TEXT NOT NULL, policy_version TEXT NOT NULL, calendar_snapshot TEXT NOT NULL,
 timezone TEXT NOT NULL, start_at TEXT NOT NULL, budget_minutes INTEGER NOT NULL CHECK(budget_minutes>0),
 due_at TEXT NOT NULL, fulfilled_at TEXT, fulfillment_event_id TEXT,
 FOREIGN KEY(fulfillment_event_id,request_id) REFERENCES interaction(id,request_id),
 CHECK(scope<>'Договорный' OR coverage_id IS NOT NULL),
 CHECK(julianday(due_at)>julianday(start_at)),
 CHECK(fulfilled_at IS NULL OR (julianday(fulfilled_at)>=julianday(start_at) AND fulfillment_event_id IS NOT NULL))
);
CREATE TABLE sla_pause (
 id TEXT NOT NULL PRIMARY KEY, clock_id TEXT NOT NULL REFERENCES sla_clock(id), start_at TEXT NOT NULL, end_at TEXT NOT NULL,
 reason TEXT NOT NULL CHECK(reason='Ожидание клиента'), request_event_id TEXT NOT NULL REFERENCES interaction(id),
 CHECK(julianday(end_at)>julianday(start_at))
);
-- Корректировка не переписывает исходный снимок; хранится отдельным фактом с автором.
CREATE TABLE deadline_adjustment (
 id TEXT NOT NULL PRIMARY KEY, clock_id TEXT NOT NULL REFERENCES sla_clock(id), recorded_at TEXT NOT NULL,
 new_due_at TEXT NOT NULL, reason TEXT NOT NULL, actor_id TEXT NOT NULL REFERENCES employee(id), evidence TEXT NOT NULL
);
CREATE TABLE breach (
 id TEXT NOT NULL PRIMARY KEY, clock_id TEXT NOT NULL UNIQUE REFERENCES sla_clock(id),
 detected_at TEXT NOT NULL, observed_at TEXT NOT NULL, evidence TEXT NOT NULL
);
CREATE TABLE benefit (
 id TEXT NOT NULL PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), billing_period TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('На проверке','Утверждено','Отклонено','Начислено')),
 free_months INTEGER NOT NULL CHECK(free_months>=0), decision TEXT NOT NULL,
 approved_by TEXT REFERENCES employee(id), notified_at TEXT,
 CHECK(status NOT IN ('Утверждено','Начислено') OR (approved_by IS NOT NULL AND free_months>=1))
);
CREATE TABLE benefit_link (
 breach_id TEXT NOT NULL PRIMARY KEY REFERENCES breach(id), benefit_id TEXT NOT NULL REFERENCES benefit(id), evidence TEXT NOT NULL
);
-- Банк: только обмен. Договорный двухдневный контроль ответа клиенту — другая сущность.
CREATE TABLE bank_handoff (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), owner_id TEXT NOT NULL REFERENCES employee(id),
 sent_at TEXT NOT NULL, channel TEXT NOT NULL CHECK(channel='Почта'),
 outbound_event_id TEXT NOT NULL, reply_at TEXT, reply_event_id TEXT, reply_status TEXT,
 FOREIGN KEY(outbound_event_id,request_id) REFERENCES interaction(id,request_id),
 FOREIGN KEY(reply_event_id,request_id) REFERENCES interaction(id,request_id),
 CHECK(reply_at IS NULL OR (julianday(reply_at)>=julianday(sent_at) AND reply_event_id IS NOT NULL))
);
CREATE TABLE financial_response (
 id TEXT NOT NULL PRIMARY KEY, request_id TEXT NOT NULL REFERENCES request(id), owner_id TEXT NOT NULL REFERENCES employee(id),
 start_at TEXT NOT NULL, due_at TEXT NOT NULL, calendar_snapshot TEXT NOT NULL,
 basis TEXT NOT NULL, terms_status TEXT NOT NULL CHECK(terms_status IN ('Подтверждено','Требует подтверждения')),
 response_at TEXT, response_event_id TEXT,
 FOREIGN KEY(response_event_id,request_id) REFERENCES interaction(id,request_id),
 CHECK(julianday(due_at)>julianday(start_at)),
 CHECK(response_at IS NULL OR (julianday(response_at)>=julianday(start_at) AND response_event_id IS NOT NULL))
);
CREATE TABLE financial_monthly_report (
 id TEXT NOT NULL PRIMARY KEY, period TEXT NOT NULL UNIQUE, owner_id TEXT NOT NULL REFERENCES employee(id),
 due_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('Запланирован','Подготовлен','Отправлен')), evidence TEXT
);
CREATE VIEW v_obligations AS
 SELECT s.*,coalesce((SELECT a.new_due_at FROM deadline_adjustment a WHERE a.clock_id=s.id ORDER BY a.recorded_at DESC,a.id DESC LIMIT 1),s.due_at) AS effective_due_at,
 CASE WHEN s.fulfilled_at IS NOT NULL THEN
 CASE WHEN julianday(s.fulfilled_at)<=julianday(coalesce((SELECT a.new_due_at FROM deadline_adjustment a WHERE a.clock_id=s.id ORDER BY a.recorded_at DESC,a.id DESC LIMIT 1),s.due_at)) THEN 'В срок' ELSE 'Просрочено' END
 WHEN EXISTS(SELECT 1 FROM breach b WHERE b.clock_id=s.id) THEN 'Открытая просрочка' ELSE 'Открыто; оценить на дату' END AS outcome
 FROM sla_clock s;
CREATE VIEW v_judge_requests AS
 SELECT r.id,r.description,s.name AS service,r.priority,r.status,q.name AS queue,e.display_name AS owner,
 r.first_contact_at,r.registered_at,r.result_at,r.result_evidence
 FROM request r LEFT JOIN service s ON s.id=r.service_id JOIN queue q ON q.id=r.queue_id JOIN employee e ON e.id=r.owner_id;
CREATE INDEX ix_request_queue ON request(queue_id,priority,first_contact_at);
CREATE INDEX ix_interaction_request ON interaction(request_id,occurred_at);
CREATE INDEX ix_sla_request ON sla_clock(request_id,kind);
CREATE TRIGGER deployment_no_overlap_insert BEFORE INSERT ON deployment WHEN NEW.confirmed=1 BEGIN
 SELECT RAISE(ABORT,'Пересечение подтверждённых размещений') WHERE EXISTS(
 SELECT 1 FROM deployment d WHERE d.terminal_id=NEW.terminal_id AND d.confirmed=1
 AND julianday(d.valid_from)<coalesce(julianday(NEW.valid_to),1e10)
 AND julianday(NEW.valid_from)<coalesce(julianday(d.valid_to),1e10)); END;
CREATE TRIGGER deployment_no_overlap_update BEFORE UPDATE ON deployment WHEN NEW.confirmed=1 BEGIN
 SELECT RAISE(ABORT,'Пересечение подтверждённых размещений') WHERE EXISTS(
 SELECT 1 FROM deployment d WHERE d.id<>OLD.id AND d.terminal_id=NEW.terminal_id AND d.confirmed=1
 AND julianday(d.valid_from)<coalesce(julianday(NEW.valid_to),1e10)
 AND julianday(NEW.valid_from)<coalesce(julianday(d.valid_to),1e10)); END;
CREATE TRIGGER coverage_no_overlap_insert BEFORE INSERT ON coverage BEGIN
 SELECT RAISE(ABORT,'Пересечение покрытий точки') WHERE EXISTS(
 SELECT 1 FROM coverage c WHERE c.point_id=NEW.point_id
 AND julianday(c.valid_from)<coalesce(julianday(NEW.valid_to),1e10)
 AND julianday(NEW.valid_from)<coalesce(julianday(c.valid_to),1e10));
 SELECT RAISE(ABORT,'Покрытие за пределами договора') WHERE NOT EXISTS(
 SELECT 1 FROM contract c WHERE c.id=NEW.contract_id AND julianday(NEW.valid_from)>=julianday(c.valid_from)
 AND (c.valid_to IS NULL OR (NEW.valid_to IS NOT NULL AND julianday(NEW.valid_to)<=julianday(c.valid_to)))); END;
CREATE TRIGGER coverage_no_overlap_update BEFORE UPDATE ON coverage BEGIN
 SELECT RAISE(ABORT,'Покрытие неизменно; оформите новую версию'); END;
CREATE TRIGGER request_original_time BEFORE UPDATE OF first_contact_at,registered_at ON request BEGIN
 SELECT RAISE(ABORT,'Исходные времена неизменны'); END;
CREATE TRIGGER request_route_insert BEFORE INSERT ON request BEGIN
 SELECT RAISE(ABORT,'Неизвестный тариф требует уточнения') WHERE NEW.coverage_id IS NULL
 AND NOT EXISTS(SELECT 1 FROM queue WHERE id=NEW.queue_id AND clarification=1);
 SELECT RAISE(ABORT,'Тариф очереди не совпадает с покрытием') WHERE NEW.coverage_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM queue q JOIN coverage c ON c.tariff_id=q.tariff_id WHERE q.id=NEW.queue_id AND c.id=NEW.coverage_id);
 SELECT RAISE(ABORT,'Покрытие не действовало при первом контакте') WHERE NEW.coverage_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM coverage c WHERE c.id=NEW.coverage_id AND julianday(NEW.first_contact_at)>=julianday(c.valid_from)
 AND (c.valid_to IS NULL OR julianday(NEW.first_contact_at)<julianday(c.valid_to))); END;
CREATE TRIGGER request_route_update BEFORE UPDATE OF queue_id,coverage_id ON request BEGIN
 SELECT RAISE(ABORT,'Неизвестный тариф требует уточнения') WHERE NEW.coverage_id IS NULL
 AND NOT EXISTS(SELECT 1 FROM queue WHERE id=NEW.queue_id AND clarification=1);
 SELECT RAISE(ABORT,'Тариф очереди не совпадает с покрытием') WHERE NEW.coverage_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM queue q JOIN coverage c ON c.tariff_id=q.tariff_id WHERE q.id=NEW.queue_id AND c.id=NEW.coverage_id);
 SELECT RAISE(ABORT,'Покрытие не действовало при первом контакте') WHERE NEW.coverage_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM coverage c WHERE c.id=NEW.coverage_id AND julianday(NEW.first_contact_at)>=julianday(c.valid_from)
 AND (c.valid_to IS NULL OR julianday(NEW.first_contact_at)<julianday(c.valid_to))); END;
CREATE TRIGGER request_owner_guard BEFORE UPDATE OF owner_id,queue_id,group_id ON request
 WHEN NEW.owner_id<>OLD.owner_id OR NEW.queue_id<>OLD.queue_id OR NEW.group_id<>OLD.group_id BEGIN
 SELECT RAISE(ABORT,'Передача требует явного принятия') WHERE NOT EXISTS(
 SELECT 1 FROM assignment a WHERE a.request_id=OLD.id AND a.from_owner_id=OLD.owner_id
 AND a.to_owner_id=NEW.owner_id AND a.to_queue_id=NEW.queue_id AND a.status='Принято' AND a.accepted_by=NEW.owner_id AND a.applied_at IS NULL); END;
CREATE TRIGGER assignment_decision_immutable BEFORE UPDATE ON assignment WHEN OLD.status<>'Предложено' AND NOT (OLD.applied_at IS NULL AND NEW.applied_at IS NOT NULL AND NEW.status=OLD.status AND NEW.id=OLD.id AND NEW.request_id=OLD.request_id AND NEW.from_owner_id=OLD.from_owner_id AND NEW.to_owner_id=OLD.to_owner_id AND NEW.to_queue_id=OLD.to_queue_id AND NEW.decided_at IS OLD.decided_at AND NEW.accepted_by IS OLD.accepted_by) BEGIN SELECT RAISE(ABORT,'Решение назначения неизменно'); END;
CREATE TRIGGER assignment_initial_status BEFORE INSERT ON assignment WHEN NEW.status<>'Предложено' BEGIN SELECT RAISE(ABORT,'Назначение создаётся как предложение'); END;
CREATE TRIGGER assignment_accept_guard BEFORE UPDATE OF status ON assignment WHEN NEW.status='Принято' BEGIN
 SELECT RAISE(ABORT,'Можно принять только предложенную передачу') WHERE OLD.status<>'Предложено';
 SELECT RAISE(ABORT,'Прежний владелец уже изменён') WHERE NOT EXISTS(
 SELECT 1 FROM request r WHERE r.id=NEW.request_id AND r.owner_id=NEW.from_owner_id); END;
CREATE TRIGGER assignment_accept AFTER UPDATE OF status ON assignment WHEN NEW.status='Принято' BEGIN
 UPDATE request SET owner_id=NEW.to_owner_id,queue_id=NEW.to_queue_id,
 group_id=(SELECT group_id FROM queue WHERE id=NEW.to_queue_id) WHERE id=NEW.request_id;
 UPDATE assignment SET applied_at=NEW.decided_at WHERE id=NEW.id; END;
CREATE TRIGGER sla_start_guard BEFORE INSERT ON sla_clock BEGIN
 SELECT RAISE(ABORT,'Часы начинаются от первого контакта') WHERE NEW.kind IN ('Реакция','Решение') AND NOT EXISTS(
 SELECT 1 FROM request r WHERE r.id=NEW.request_id AND julianday(r.first_contact_at)=julianday(NEW.start_at));
 SELECT RAISE(ABORT,'Покрытие SLA не соответствует обращению') WHERE NEW.scope='Договорный' AND NOT EXISTS(
 SELECT 1 FROM request r JOIN coverage c ON c.id=NEW.coverage_id
 WHERE r.id=NEW.request_id AND r.point_id=c.point_id AND c.id=r.coverage_id);
 END;
CREATE TRIGGER sla_snapshot_immutable BEFORE UPDATE OF request_id,kind,scope,coverage_id,tariff_snapshot,priority_snapshot,policy_version,calendar_snapshot,timezone,start_at,budget_minutes,due_at ON sla_clock BEGIN
 SELECT RAISE(ABORT,'Снимок SLA неизменен; используйте deadline_adjustment'); END;
CREATE TRIGGER pause_guard BEFORE INSERT ON sla_pause BEGIN
 SELECT RAISE(ABORT,'Пауза только решения некритичного после реакции') WHERE NOT EXISTS(
 SELECT 1 FROM sla_clock s JOIN request r ON r.id=s.request_id WHERE s.id=NEW.clock_id AND s.kind='Решение'
 AND s.priority_snapshot<>'Критический' AND r.priority<>'Критический'
 AND EXISTS(SELECT 1 FROM sla_clock reaction WHERE reaction.request_id=r.id AND reaction.kind='Реакция'
 AND reaction.fulfilled_at IS NOT NULL AND julianday(reaction.fulfilled_at)<=julianday(NEW.start_at)));
 SELECT RAISE(ABORT,'Предел пауз 24 часа') WHERE
 coalesce((SELECT sum((julianday(p.end_at)-julianday(p.start_at))*1440) FROM sla_pause p JOIN sla_clock s ON s.id=p.clock_id
 WHERE s.request_id=(SELECT request_id FROM sla_clock WHERE id=NEW.clock_id)),0)
 +(julianday(NEW.end_at)-julianday(NEW.start_at))*1440>1440.00001; END;
CREATE TRIGGER breach_guard BEFORE INSERT ON breach BEGIN
 SELECT RAISE(ABORT,'Нарушение требует доказанной просрочки') WHERE NOT EXISTS(
 SELECT 1 FROM v_obligations s WHERE s.id=NEW.clock_id AND julianday(NEW.observed_at)>julianday(s.effective_due_at)
 AND (s.fulfilled_at IS NULL OR julianday(s.fulfilled_at)>julianday(s.effective_due_at))); END;
CREATE TRIGGER benefit_link_guard BEFORE INSERT ON benefit_link BEGIN
 SELECT RAISE(ABORT,'Основание месяца: критичное решение Бизнес+ того же договора') WHERE NOT EXISTS(
 SELECT 1 FROM breach b JOIN sla_clock s ON s.id=b.clock_id JOIN coverage c ON c.id=s.coverage_id
 JOIN benefit f ON f.id=NEW.benefit_id WHERE b.id=NEW.breach_id AND s.scope='Договорный'
 AND s.kind='Решение' AND s.tariff_snapshot='Бизнес+' AND s.priority_snapshot='Критический' AND f.contract_id=c.contract_id); END;
CREATE TRIGGER support_group_stable_id BEFORE UPDATE OF id ON support_group WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER employee_stable_id BEFORE UPDATE OF id ON employee WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER tariff_stable_id BEFORE UPDATE OF id ON tariff WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER queue_stable_id BEFORE UPDATE OF id ON queue WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER client_stable_id BEFORE UPDATE OF id ON client WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER contact_stable_id BEFORE UPDATE OF id ON contact WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER point_stable_id BEFORE UPDATE OF id ON point WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER terminal_stable_id BEFORE UPDATE OF id ON terminal WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER deployment_stable_id BEFORE UPDATE OF id ON deployment WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER contract_stable_id BEFORE UPDATE OF id ON contract WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER coverage_stable_id BEFORE UPDATE OF id ON coverage WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER service_stable_id BEFORE UPDATE OF id ON service WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER incident_stable_id BEFORE UPDATE OF id ON incident WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER request_stable_id BEFORE UPDATE OF id ON request WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER assignment_stable_id BEFORE UPDATE OF id ON assignment WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER interaction_stable_id BEFORE UPDATE OF id ON interaction WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER source_record_stable_id BEFORE UPDATE OF id ON source_record WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER request_link_stable_id BEFORE UPDATE OF id ON request_link WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER repair_task_stable_id BEFORE UPDATE OF id ON repair_task WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER visit_stable_id BEFORE UPDATE OF id ON visit WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER article_stable_id BEFORE UPDATE OF id ON article WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER sla_clock_stable_id BEFORE UPDATE OF id ON sla_clock WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER sla_pause_stable_id BEFORE UPDATE OF id ON sla_pause WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER deadline_adjustment_stable_id BEFORE UPDATE OF id ON deadline_adjustment WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER breach_stable_id BEFORE UPDATE OF id ON breach WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER benefit_stable_id BEFORE UPDATE OF id ON benefit WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER bank_handoff_stable_id BEFORE UPDATE OF id ON bank_handoff WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER financial_response_stable_id BEFORE UPDATE OF id ON financial_response WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER financial_monthly_report_stable_id BEFORE UPDATE OF id ON financial_monthly_report WHEN NEW.id<>OLD.id BEGIN SELECT RAISE(ABORT,'Внутренний ID неизменен'); END;
CREATE TRIGGER sla_clock_no_delete BEFORE DELETE ON sla_clock BEGIN SELECT RAISE(ABORT,'Аудит не удаляется'); END;
CREATE TRIGGER assignment_no_delete BEFORE DELETE ON assignment BEGIN SELECT RAISE(ABORT,'Аудит не удаляется'); END;
CREATE TRIGGER interaction_no_delete BEFORE DELETE ON interaction BEGIN SELECT RAISE(ABORT,'Аудит не удаляется'); END;
CREATE TRIGGER breach_no_delete BEFORE DELETE ON breach BEGIN SELECT RAISE(ABORT,'Аудит не удаляется'); END;
CREATE TRIGGER deadline_adjustment_no_delete BEFORE DELETE ON deadline_adjustment BEGIN SELECT RAISE(ABORT,'Аудит не удаляется'); END;
CREATE TRIGGER interaction_no_update BEFORE UPDATE ON interaction BEGIN SELECT RAISE(ABORT,'Факт аудита неизменен'); END;
CREATE TRIGGER breach_no_update BEFORE UPDATE ON breach BEGIN SELECT RAISE(ABORT,'Факт аудита неизменен'); END;
CREATE TRIGGER deadline_adjustment_no_update BEFORE UPDATE ON deadline_adjustment BEGIN SELECT RAISE(ABORT,'Факт аудита неизменен'); END;
COMMIT;
