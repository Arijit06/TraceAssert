package com.traceassert;

import io.restassured.RestAssured;
import org.testng.annotations.BeforeMethod;
import org.testng.annotations.Listeners;
import org.testng.annotations.Test;

@Listeners(TraceAssertExtension.class)
public class OrderFlowTest {

    private TraceAssertFactory traceAssert;

    @BeforeMethod
    public void setUp() {
        RestAssured.baseURI = "http://localhost";
        RestAssured.port = 5000;
    }

    @Test
    public void testOrderFlowSpans() {
        traceAssert = new TraceAssertFactory("service-a");
        traceAssert.capture();

        RestAssured.given()
            .when()
            .get("/order")
            .then()
            .statusCode(200);

        TraceAssertions ta = traceAssert.fetch(10);

        ta.assertSpanCount(10);
        ta.assertServiceCalled("service-a");
        ta.assertServiceCalled("service-b");
        ta.assertServiceCalled("service-c");
        ta.assertServiceCalled("service-d");

        ta.span("check-inventory")
          .assertExists()
          .assertAttribute("order.item", "widget")
          .assertAttribute("order.quantity", 3)
          .assertDurationUnderMs(100);

        ta.span("db-query")
          .assertExists()
          .assertAttribute("db.system", "postgresql")
          .assertDurationUnderMs(50);

        ta.span("publish-to-kafka")
          .assertExists()
          .assertAttribute("messaging.system", "kafka")
          .assertAttribute("messaging.destination", "order-placed")
          .assertAttribute("order.item", "widget");

        ta.span("consume-order")
          .assertExists()
          .assertAttribute("messaging.system", "kafka")
          .assertAttribute("order.id", "42");

        ta.span("process-order")
          .assertExists()
          .assertAttribute("order.status", "processing");
    }

    @Test
    public void testKafkaMessageAttributes() {
        traceAssert = new TraceAssertFactory("service-a");
        traceAssert.capture();

        RestAssured.given()
            .when()
            .get("/order")
            .then()
            .statusCode(200);

        TraceAssertions ta = traceAssert.fetch(10);

        ta.span("publish-to-kafka")
          .assertAttribute("messaging.destination", "order-placed")
          .assertAttribute("order.item", "widget")
          .assertAttribute("order.quantity", 3)
          .assertAttribute("messaging.message_id", "42");

        ta.span("consume-order")
          .assertAttribute("order.id", "42")
          .assertAttribute("order.item", "widget")
          .assertAttribute("order.quantity", 3);
    }

    @Test
    public void testServiceCDirectCall() {
        TraceAssertFactory factory = new TraceAssertFactory("service-c");
        factory.capture();

        RestAssured.baseURI = "http://localhost";
        RestAssured.port = 5002;

        RestAssured.given()
            .when()
            .get("/check")
            .then()
            .statusCode(200);

        TraceAssertions ta = factory.fetch(2);

        ta.assertServiceCalled("service-c");
        ta.assertServiceNotCalled("service-b");
        ta.assertServiceNotCalled("service-a");

        ta.span("db-query")
          .assertExists()
          .assertAttribute("db.system", "postgresql");
    }
}