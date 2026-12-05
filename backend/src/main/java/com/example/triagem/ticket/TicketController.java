package com.example.triagem.ticket;

import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import com.example.triagem.ticket.TicketDtos.CustomerTicketResponse;
import com.example.triagem.ticket.TicketDtos.CreateTicketRequest;
import com.example.triagem.ticket.TicketDtos.ReviewRequest;
import com.example.triagem.ticket.TicketDtos.TicketResponse;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/tickets")
public class TicketController {

    private final TicketService service;

    public TicketController(TicketService service) {
        this.service = service;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public TicketResponse create(@Valid @RequestBody CreateTicketRequest req, CurrentUser user) {
        return TicketResponse.from(service.create(req, user));
    }

    @GetMapping
    public List<Object> list(@RequestParam(required = false) TicketStatus status, CurrentUser user) {
        return service.list(status, user).stream().map(t -> view(t, user)).toList();
    }

    @GetMapping("/{id}")
    public Object get(@PathVariable String id, CurrentUser user) {
        return view(service.get(id, user), user);
    }

    /** Projeção escolhida pelo PAPEL do token, nunca por parâmetro da requisição (spec 002, D4). */
    static Object view(Ticket t, CurrentUser user) {
        return user.role() == Role.CLIENTE ? CustomerTicketResponse.from(t) : TicketResponse.from(t);
    }

    /** Só a equipe revisa (RF-10); o revisor vem do token, e um {@code reviewerId} no corpo é ignorado (C4). */
    @PostMapping("/{id}/review")
    @PreAuthorize("hasAnyRole('ATENDENTE','SUPERVISOR')")
    public TicketResponse review(@PathVariable String id, @Valid @RequestBody ReviewRequest req, CurrentUser user) {
        return TicketResponse.from(service.review(id, req, user));
    }
}
