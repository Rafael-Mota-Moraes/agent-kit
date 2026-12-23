package main

import (
	kit "agent-kit/internal/runtime"
	"encoding/json"
	"net"
	"strings"
	"testing"
	"time"
)

func TestMCPTaskLifecycle(t *testing.T) {
	t.Setenv("XDG_RUNTIME_DIR", t.TempDir())
	listener, err := net.Listen("unix", socket())
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	queries := make(chan chan kit.Response, 4)
	go func() {
		for {
			c, err := listener.Accept()
			if err != nil {
				return
			}
			go func() {
				defer c.Close()
				var req kit.Request
				if json.NewDecoder(c).Decode(&req) != nil {
					return
				}
				answer := make(chan kit.Response, 1)
				queries <- answer
				select {
				case r := <-answer:
					json.NewEncoder(c).Encode(r)
				case <-time.After(5 * time.Second):
				}
			}()
		}
	}()
	respond := func(response kit.Response) {
		select {
		case answer := <-queries:
			answer <- response
		case <-time.After(3 * time.Second):
			t.Error("consulta ausente")
		}
	}
	client, server := net.Pipe()
	defer client.Close()
	client.SetDeadline(time.Now().Add(8 * time.Second))
	go func() { defer server.Close(); serveMCP(server, server) }()
	enc, dec := json.NewEncoder(client), json.NewDecoder(client)
	call := func(method string, params object) object {
		t.Helper()
		if err := enc.Encode(object{"jsonrpc": "2.0", "id": 1, "method": method, "params": params}); err != nil {
			t.Fatal(err)
		}
		var msg struct {
			Result object
			Error  object
		}
		if err := dec.Decode(&msg); err != nil {
			t.Fatal(err)
		}
		if msg.Error != nil {
			return msg.Error
		}
		return msg.Result
	}
	if d := call("server/discover", nil); d["resultType"] != "complete" {
		t.Fatal(d)
	}
	params := object{"name": "search", "arguments": object{"session": "test", "text": "Auriverde"},
		"_meta": object{"io.modelcontextprotocol/clientCapabilities": object{"extensions": object{tasksExtension: object{}}}}}
	start := call("tools/call", params)
	if start["resultType"] != "task" || start["status"] != "working" || start["statusMessage"] == nil {
		t.Fatal(start)
	}
	ref := object{"taskId": start["taskId"]}
	if got := call("tasks/get", ref); got["status"] != "working" {
		t.Fatal(got)
	}
	if got := call("tasks/get", object{"taskId": "unknown"}); got["code"] == nil {
		t.Fatal(got)
	}
	respond(kit.Response{Result: "Auriverde"})
	// A leitura só pode ser entregue se a sessão ainda permitir consultas.
	for _, mode := range []string{"normal", "isolated"} {
		go respond(kit.Response{Result: object{"Mode": mode}})
		var got object
		for {
			got = call("tasks/get", ref)
			if got["status"] != "working" {
				break
			}
			time.Sleep(time.Millisecond)
		}
		raw, _ := json.Marshal(got)
		if got["status"] != "completed" || strings.Contains(string(raw), "Auriverde") != (mode == "normal") {
			t.Fatal(got)
		}
	}
	start = call("tools/call", params)
	ref = object{"taskId": start["taskId"]}
	if got := call("tasks/cancel", ref); got["resultType"] != "complete" {
		t.Fatal(got)
	}
	respond(kit.Response{Result: "descartar"})
	if got := call("tasks/get", ref); got["status"] != "cancelled" || got["result"] != nil {
		t.Fatal(got)
	}
	if got := call("initialize", object{"protocolVersion": "2025-11-25"}); got["resultType"] != nil {
		t.Fatal(got)
	}
	go respond(kit.Response{Result: "ok"})
	if got := call("tools/call", params); got["isError"] != false || got["resultType"] != nil {
		t.Fatal(got)
	}
}
