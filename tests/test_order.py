
import requests


def test_order_flow_spans(trace_assert):
    factory = trace_assert("service-a")
    factory.capture()

    response = requests.get("http://localhost:5000/order")
    assert response.status_code == 200

    ta = factory.fetch(expected_spans=10)

    ta.assert_span_count(10)
    ta.assert_service_called("service-a")
    ta.assert_service_called("service-b")
    ta.assert_service_called("service-c")
    ta.assert_service_called("service-d")

    ta.span("check-inventory") \
      .assert_exists() \
      .assert_attribute("order.item", "widget") \
      .assert_attribute("order.quantity", 3) \
      .assert_duration_under_ms(100)

    ta.span("db-query") \
      .assert_exists() \
      .assert_attribute("db.system", "postgresql") \
      .assert_duration_under_ms(50)

    ta.span("publish-to-kafka") \
      .assert_exists() \
      .assert_attribute("messaging.system", "kafka") \
      .assert_attribute("messaging.destination", "order-placed")

    ta.span("consume-order") \
      .assert_exists() \
      .assert_attribute("messaging.system", "kafka") \
      .assert_attribute("order.id", 42)

    ta.span("process-order") \
      .assert_exists() \
      .assert_attribute("order.status", "processing")


def test_kafka_message_attributes(trace_assert):
    factory = trace_assert("service-a")
    factory.capture()

    response = requests.get("http://localhost:5000/order")
    assert response.status_code == 200

    ta = factory.fetch(expected_spans=10)

    ta.span("publish-to-kafka") \
      .assert_attribute("messaging.destination", "order-placed") \
      .assert_attribute("order.item", "widget") \
      .assert_attribute("order.quantity", 3) \
      .assert_attribute("messaging.message_id", 42)

    ta.span("consume-order") \
      .assert_attribute("order.id", 42) \
      .assert_attribute("order.item", "widget") \
      .assert_attribute("order.quantity", 3)


def test_service_c_called_directly(trace_assert):
    factory = trace_assert("service-c")
    factory.capture()

    response = requests.get("http://localhost:5002/check")
    assert response.status_code == 200

    ta = factory.fetch(expected_spans=2)

    ta.assert_service_called("service-c")
    ta.assert_service_not_called("service-b")
    ta.assert_service_not_called("service-a")

    ta.span("db-query") \
      .assert_exists() \
      .assert_attribute("db.system", "postgresql")