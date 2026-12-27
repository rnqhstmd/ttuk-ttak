package com.acme.report.facade;

@Component
public class ReportFacade {
    private final ReportService reportService;

    public String list() {
        return reportService.list();
    }
}
