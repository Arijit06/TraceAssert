package com.traceassert;

import org.testng.ITestContext;
import org.testng.ITestListener;
import org.testng.ITestResult;

/**
 * TestNG listener that provides TraceAssertFactory to tests.
 *
 * Usage in test class:
 *   @Listeners(TraceAssertExtension.class)
 *   public class MyTest {
 *       private TraceAssertFactory traceAssert;
 *
 *       @BeforeMethod
 *       public void setUp() {
 *           traceAssert = new TraceAssertFactory("service-a");
 *           traceAssert.capture();
 *       }
 *   }
 *
 * Unlike JUnit 5 Extensions, TestNG doesn't inject parameters
 * into test methods directly. The standard TestNG pattern is
 * to set up shared objects in @BeforeMethod instead.
 */
public class TraceAssertExtension implements ITestListener {

    /**
     * Runs before the entire test suite starts.
     * Good place for global setup — we don't need any here
     * since each test manages its own factory.
     */
    @Override
    public void onStart(ITestContext context) {
        System.out.println("TraceAssert — test suite starting");
    }

    /**
     * Runs after the entire test suite finishes.
     */
    @Override
    public void onFinish(ITestContext context) {
        System.out.println("TraceAssert — test suite complete");
    }

    /**
     * Runs before each individual test method.
     * We could do per-test setup here but @BeforeMethod
     * in the test class is cleaner and more explicit.
     */
    @Override
    public void onTestStart(ITestResult result) {
        System.out.println("Running: " + result.getName());
    }

    /**
     * Runs when a test passes.
     */
    @Override
    public void onTestSuccess(ITestResult result) {
        System.out.println("PASSED: " + result.getName());
    }

    /**
     * Runs when a test fails.
     * Prints the failure reason clearly.
     */
    @Override
    public void onTestFailure(ITestResult result) {
        System.out.println("FAILED: " + result.getName());
        Throwable cause = result.getThrowable();
        if (cause != null) {
            System.out.println("Reason: " + cause.getMessage());
        }
    }

    /**
     * Runs when a test is skipped.
     */
    @Override
    public void onTestSkipped(ITestResult result) {
        System.out.println("SKIPPED: " + result.getName());
    }
}