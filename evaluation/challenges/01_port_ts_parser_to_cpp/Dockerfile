FROM gcc:13
WORKDIR /workspace
COPY starter/ ./
RUN g++ -std=c++20 -O2 solution.cpp -o solution
CMD ["./solution"]
