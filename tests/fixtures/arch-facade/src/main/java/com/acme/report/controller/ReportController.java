package com.acme.report.controller;

@RestController
@RequestMapping("/api/report")
public class ReportController {
    private final ReportFacade reportFacade;
    private final ExcelSupport excelSupport;

    @GetMapping("/list")
    public String list() {
        return reportFacade.list();
    }
}
